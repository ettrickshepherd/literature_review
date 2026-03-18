from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from literature_review.config import ParserConfig
from literature_review.models import ParsedArtifact


class ParserAdapter(ABC):
    name = "base"

    @abstractmethod
    def parse(self, parser: ParserConfig, file_path: Path, output_dir: Path) -> ParsedArtifact:
        raise NotImplementedError
