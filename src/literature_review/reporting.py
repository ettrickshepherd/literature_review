from __future__ import annotations

from pathlib import Path

from literature_review.models import ReviewDecision
from literature_review.util import ensure_directory, stable_json


def write_review_report(report_dir: Path, run_id: int, stage: str, records: list[dict[str, object]], decisions: list[ReviewDecision]) -> tuple[Path, Path]:
    ensure_directory(report_dir)
    text_path = report_dir / f"review_run_{run_id}.txt"
    json_path = report_dir / f"review_run_{run_id}.json"

    record_map = {int(record["id"]): record for record in records}
    lines = [
        f"Review Run: {run_id}",
        f"Stage: {stage}",
        f"Records Reviewed: {len(decisions)}",
        "",
    ]
    for decision in decisions:
        record = record_map[decision.record_id]
        lines.append(f"[{decision.record_id}] {record['title']}")
        lines.append(f"Decision: {decision.decision.upper()} | Confidence: {decision.confidence} | Manual QA: {decision.needs_manual_review}")
        lines.append(f"Reason: {decision.reason}")
        if decision.notes:
            lines.append(f"Notes: {decision.notes}")
        lines.append("")

    text_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    json_path.write_text(
        stable_json(
            {
                "run_id": run_id,
                "stage": stage,
                "records": records,
                "decisions": [decision.to_dict() for decision in decisions],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return text_path, json_path
