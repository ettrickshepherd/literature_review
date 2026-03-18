from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class NormalizedRecord:
    title: str
    abstract: str | None = None
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    journal: str | None = None
    record_type: str | None = None
    language: str | None = None
    source_name: str | None = None
    source_url: str | None = None
    full_text_url: str | None = None
    identifiers: dict[str, str] = field(default_factory=dict)
    raw_payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class SearchOutcome:
    source_name: str
    query_text: str
    total_hits: int | None
    records: list[NormalizedRecord]
    raw_query: str | None = None


@dataclass(slots=True)
class ReviewDecision:
    record_id: int
    decision: str
    reason: str
    confidence: str = "medium"
    notes: str | None = None
    needs_manual_review: bool = False
    raw_response: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ParsedArtifact:
    parser_name: str
    parser_version: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    quality_metrics: dict[str, Any] = field(default_factory=dict)
    raw_output_path: Path | None = None
