from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from literature_review.config import SourceConfig
from literature_review.models import NormalizedRecord, SearchOutcome


class SourceAdapter(ABC):
    name = "base"

    @abstractmethod
    def search(self, source: SourceConfig, query: str, limit: int) -> SearchOutcome:
        raise NotImplementedError

    def fetch_abstract(self, source: SourceConfig, record: NormalizedRecord) -> str | None:
        return record.abstract

    def fetch_full_text_url(self, source: SourceConfig, record: NormalizedRecord) -> str | None:
        return record.full_text_url

    def import_file(self, source: SourceConfig, path: Path) -> list[NormalizedRecord]:
        raise NotImplementedError(f"{self.name} does not support file import")
