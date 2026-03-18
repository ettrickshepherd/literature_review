from __future__ import annotations

from pathlib import Path

from literature_review.config import StageConfig

DEFAULT_OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["records"],
    "properties": {
        "records": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["record_id", "decision", "reason", "confidence", "needs_manual_review"],
                "properties": {
                    "record_id": {"type": "integer"},
                    "decision": {"type": "string"},
                    "reason": {"type": "string"},
                    "confidence": {"type": "string"},
                    "notes": {"type": ["string", "null"]},
                    "needs_manual_review": {"type": "boolean"},
                },
            },
        }
    },
}


def read_rule_file(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def render_record_block(record: dict[str, object], missing_abstract_policy: str) -> str:
    title = str(record["title"])
    abstract = (record.get("abstract") or "").strip() if isinstance(record.get("abstract"), str) else ""
    lines = [f"Record ID: {record['id']}", f"Title: {title}"]
    if abstract:
        lines.append(f"Abstract: {abstract}")
    elif missing_abstract_policy == "title_only":
        lines.append("Abstract: [No abstract available; decide conservatively from title and metadata only]")
    else:
        lines.append("Abstract: [Missing]")
    if record.get("year"):
        lines.append(f"Year: {record['year']}")
    if record.get("journal"):
        lines.append(f"Journal: {record['journal']}")
    return "\n".join(lines)


def build_user_prompt(stage: StageConfig, records: list[dict[str, object]]) -> str:
    rendered = [render_record_block(record, stage.missing_abstract_policy) for record in records]
    return (
        "Review the following literature records.\n"
        f"Stage: {stage.name}\n"
        f"Uncertain cases must default to: {stage.uncertain_decision.upper()}\n"
        "Return JSON only with the required schema.\n\n"
        + "\n\n---\n\n".join(rendered)
    )


def validate_review_payload(payload: dict[str, object], expected_ids: set[int]) -> tuple[bool, str]:
    records = payload.get("records")
    if not isinstance(records, list):
        return False, "Payload missing records list"
    seen: set[int] = set()
    for item in records:
        if not isinstance(item, dict):
            return False, "Record entry is not an object"
        record_id = item.get("record_id")
        decision = item.get("decision")
        reason = item.get("reason")
        if not isinstance(record_id, int):
            return False, "record_id must be an integer"
        if record_id not in expected_ids:
            return False, f"Unexpected record_id: {record_id}"
        if record_id in seen:
            return False, f"Duplicate record_id: {record_id}"
        if not isinstance(decision, str) or not decision.strip():
            return False, f"Missing decision for {record_id}"
        if not isinstance(reason, str) or not reason.strip():
            return False, f"Missing reason for {record_id}"
        seen.add(record_id)
    missing = expected_ids - seen
    if missing:
        return False, f"Missing decisions for ids: {sorted(missing)}"
    return True, "ok"
