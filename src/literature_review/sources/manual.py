from __future__ import annotations

import csv
import json
from pathlib import Path

from literature_review.config import SourceConfig
from literature_review.models import NormalizedRecord, SearchOutcome
from literature_review.sources.base import SourceAdapter


class ManualAdapter(SourceAdapter):
    name = "manual"

    def search(self, source: SourceConfig, query: str, limit: int) -> SearchOutcome:
        raise NotImplementedError("Manual adapter does not support remote search")

    def import_file(self, source: SourceConfig, path: Path) -> list[NormalizedRecord]:
        if path.suffix.lower() == ".jsonl":
            records = []
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                payload = json.loads(line)
                records.append(
                    NormalizedRecord(
                        title=payload["title"],
                        abstract=payload.get("abstract"),
                        authors=list(payload.get("authors", [])),
                        year=payload.get("year"),
                        journal=payload.get("journal"),
                        record_type=payload.get("record_type"),
                        language=payload.get("language"),
                        source_name=source.name,
                        source_url=payload.get("source_url"),
                        full_text_url=payload.get("full_text_url"),
                        identifiers=dict(payload.get("identifiers", {})),
                        raw_payload=payload,
                    )
                )
            return records
        if path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                return [
                    NormalizedRecord(
                        title=row["title"],
                        abstract=row.get("abstract") or None,
                        authors=[author.strip() for author in row.get("authors", "").split(";") if author.strip()],
                        year=int(row["year"]) if row.get("year") else None,
                        journal=row.get("journal") or None,
                        source_name=source.name,
                        identifiers={k[11:]: v for k, v in row.items() if k.startswith("identifier_") and v},
                        raw_payload=row,
                    )
                    for row in reader
                ]
        raise ValueError(f"Unsupported manual import format: {path}")
