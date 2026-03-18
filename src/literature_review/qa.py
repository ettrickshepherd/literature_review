from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from literature_review.db import Database


def load_labels(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".jsonl":
        labels = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                labels.append(json.loads(line))
        return labels
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            return payload
        return payload.get("labels", [])
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError(f"Unsupported label file format: {path}")


def import_labels(database: Database, run_id: int, labels_path: Path, reviewer: str) -> int:
    labels = load_labels(labels_path)
    count = 0
    for label in labels:
        database.insert_manual_label(
            run_id=run_id,
            record_id=int(label["record_id"]),
            decision=str(label["decision"]).lower(),
            reviewer=reviewer,
            notes=str(label.get("notes", "")),
        )
        count += 1
    return count
