from __future__ import annotations

import subprocess
from pathlib import Path

from literature_review.config import ParserConfig
from literature_review.models import ParsedArtifact
from literature_review.parsers.base import ParserAdapter
from literature_review.util import ensure_directory


class OpenDataLoaderPDFParser(ParserAdapter):
    name = "opendataloader_pdf"

    def parse(self, parser: ParserConfig, file_path: Path, output_dir: Path) -> ParsedArtifact:
        command = parser.extra.get("command")
        if not command:
            raise RuntimeError("Configure parsers[].command for opendataloader_pdf, for example a wrapper script around the project CLI.")
        target_dir = ensure_directory(output_dir / self.name / file_path.stem)
        completed = subprocess.run(
            [str(command), str(file_path), str(target_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
        output_path = target_dir / "stdout.txt"
        output_path.write_text(completed.stdout, encoding="utf-8")
        return ParsedArtifact(
            parser_name=self.name,
            parser_version="external",
            text=completed.stdout,
            metadata={"stderr": completed.stderr.strip()},
            quality_metrics={"characters": len(completed.stdout)},
            raw_output_path=output_path,
        )
