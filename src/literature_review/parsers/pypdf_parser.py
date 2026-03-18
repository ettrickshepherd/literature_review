from __future__ import annotations

from pathlib import Path

from literature_review.config import ParserConfig
from literature_review.models import ParsedArtifact
from literature_review.parsers.base import ParserAdapter
from literature_review.util import ensure_directory


class PyPDFParser(ParserAdapter):
    name = "pypdf"

    def parse(self, parser: ParserConfig, file_path: Path, output_dir: Path) -> ParsedArtifact:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("pypdf is not installed. Install the optional `pdf` extra to use this parser.") from exc
        reader = PdfReader(file_path)
        text_parts: list[str] = []
        for page_index, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                text_parts.append(f"--- Page {page_index} ---\n{page_text.strip()}")
        text = "\n\n".join(text_parts)
        target_dir = ensure_directory(output_dir / self.name)
        output_path = target_dir / f"{file_path.stem}.txt"
        output_path.write_text(text, encoding="utf-8")
        metadata = {key: str(value) for key, value in (reader.metadata or {}).items()}
        return ParsedArtifact(
            parser_name=self.name,
            parser_version="1",
            text=text,
            metadata=metadata,
            quality_metrics={"pages": len(reader.pages), "characters": len(text), "nonempty_pages": len(text_parts)},
            raw_output_path=output_path,
        )
