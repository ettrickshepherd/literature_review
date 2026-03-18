from __future__ import annotations

import json
from typing import Any

from literature_review.config import AppConfig, StageConfig
from literature_review.db import Database
from literature_review.models import ReviewDecision
from literature_review.reporting import write_review_report
from literature_review.rules import build_user_prompt, read_rule_file, validate_review_payload
from literature_review.sampling import batch_records, select_sample
from literature_review.util import compact_json, ensure_directory


class ReviewError(RuntimeError):
    pass


class MockReviewClient:
    def review_batch(self, stage: StageConfig, system_prompt: str, records: list[dict[str, object]]) -> list[ReviewDecision]:
        decisions: list[ReviewDecision] = []
        for record in records:
            title = str(record["title"]).lower()
            abstract = str(record.get("abstract") or "").lower()
            text = f"{title} {abstract}"
            decision = stage.uncertain_decision
            confidence = "low"
            reason = "Defaulted to conservative maybe because the heuristic was unsure."
            needs_manual_review = True
            if any(term in text for term in ("habituation", "conditioning", "systematic review", "meta-analysis", "learning")):
                decision = "include"
                confidence = "medium"
                reason = "Keyword heuristic found review-relevant learning terminology."
                needs_manual_review = False
            elif any(term in text for term in ("cancer", "toxicity", "apoptosis", "drug screening")):
                decision = "exclude"
                confidence = "medium"
                reason = "Keyword heuristic found likely out-of-scope biomedical or screening language."
                needs_manual_review = False
            if not (record.get("abstract") or "").strip() and stage.missing_abstract_policy == "title_only":
                decision = stage.uncertain_decision
                confidence = "low"
                reason = "No abstract available; held for manual review under title-only policy."
                needs_manual_review = True
            decisions.append(
                ReviewDecision(
                    record_id=int(record["id"]),
                    decision=decision,
                    reason=reason,
                    confidence=confidence,
                    needs_manual_review=needs_manual_review,
                    raw_response={"provider": "mock"},
                )
            )
        return decisions


class LiteLLMReviewClient:
    def review_batch(self, stage: StageConfig, system_prompt: str, records: list[dict[str, object]]) -> list[ReviewDecision]:
        try:
            from litellm import completion
        except ImportError as exc:
            raise ReviewError(
                "LiteLLM is not installed. Run with `uv run --project literature_review --extra models ...` or install the optional dependency."
            ) from exc

        user_prompt = build_user_prompt(stage, records)
        response = completion(
            model=stage.model.model,
            temperature=stage.model.temperature,
            max_tokens=stage.model.max_tokens,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            **stage.model.extra_params,
        )
        content = response.choices[0].message.content
        if isinstance(content, list):
            content = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
        payload = json.loads(content)
        expected_ids = {int(record["id"]) for record in records}
        valid, message = validate_review_payload(payload, expected_ids)
        if not valid:
            raise ReviewError(f"Model returned invalid payload: {message}")
        decisions: list[ReviewDecision] = []
        for item in payload["records"]:
            decisions.append(
                ReviewDecision(
                    record_id=int(item["record_id"]),
                    decision=str(item["decision"]).lower(),
                    reason=str(item["reason"]),
                    confidence=str(item.get("confidence", "medium")),
                    notes=item.get("notes"),
                    needs_manual_review=bool(item.get("needs_manual_review", False)),
                    raw_response=item,
                )
            )
        return decisions


def _build_client(stage: StageConfig):
    if stage.model.provider == "mock":
        return MockReviewClient()
    return LiteLLMReviewClient()


def run_review(
    config: AppConfig,
    database: Database,
    stage_name: str,
    limit: int | None,
    sample_only: bool,
    seed: int | None,
    commit_requested: bool,
) -> dict[str, Any]:
    stage = config.stages[stage_name]
    system_prompt = read_rule_file(stage.rule_file)
    candidate_records = database.fetch_stage_records(stage_name=stage_name, where_sql=stage.cohort_sql, limit=stage.review_limit)
    if sample_only:
        candidate_records = select_sample(candidate_records, limit or stage.sample_size, seed=seed)
    elif limit is not None:
        candidate_records = list(candidate_records[:limit])

    if not candidate_records:
        raise ReviewError(f"No records available for stage {stage_name}")

    run_id = database.create_review_run(
        stage_name=stage_name,
        stage=stage,
        cohort_sql=stage.cohort_sql,
        sample_size=len(candidate_records),
        random_seed=seed,
        commit_requested=commit_requested,
        config_snapshot=compact_json(
            {
                "config_path": str(config.config_path),
                "stage": stage_name,
                "sample_only": sample_only,
                "limit": limit,
            }
        ),
    )

    database.attach_review_run_records(run_id, [int(record["id"]) for record in candidate_records])

    client = _build_client(stage)
    decisions: list[ReviewDecision] = []
    for batch_index, batch in enumerate(batch_records(candidate_records, stage.batch_size)):
        batch_decisions = client.review_batch(stage, system_prompt, batch)
        database.insert_review_decisions(run_id, batch_index, stage, batch_decisions, committed=False)
        decisions.extend(batch_decisions)

    report_dir = ensure_directory(config.storage.reports_dir / f"run_{run_id}")
    text_path, json_path = write_review_report(report_dir, run_id, stage_name, candidate_records, decisions)
    database.finalize_review_run(run_id, status="completed", report_dir=report_dir, text_report_path=text_path, json_report_path=json_path)

    return {
        "run_id": run_id,
        "stage": stage_name,
        "records_reviewed": len(candidate_records),
        "decisions": [decision.to_dict() for decision in decisions],
        "report_dir": str(report_dir),
        "text_report": str(text_path),
        "json_report": str(json_path),
    }
