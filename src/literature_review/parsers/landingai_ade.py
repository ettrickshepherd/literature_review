from __future__ import annotations

from pathlib import Path

from literature_review.config import ParserConfig
from literature_review.models import ParsedArtifact
from literature_review.parsers.base import ParserAdapter


class LandingAIADEParser(ParserAdapter):
    name = "landingai_ade"

    def parse(self, parser: ParserConfig, file_path: Path, output_dir: Path) -> ParsedArtifact:
        raise RuntimeError(
            "LandingAI ADE is supported as an adapter slot only. Configure an external wrapper command or SDK integration before using this parser in production."
        )
