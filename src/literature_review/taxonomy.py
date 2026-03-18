from __future__ import annotations

import json
from pathlib import Path

from literature_review.db import Database


def seed_taxonomy_file(database: Database, path: Path) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    for scheme in payload.get("schemes", []):
        scheme_id = database.upsert_taxonomy_scheme(
            name=scheme["name"],
            description=scheme.get("description", ""),
            multi_value=bool(scheme.get("multi_value", True)),
        )
        for term in scheme.get("terms", []):
            database.upsert_taxonomy_term(
                scheme_id=scheme_id,
                slug=term["slug"],
                label=term.get("label", term["slug"]),
                description=term.get("description", ""),
                parent_slug=term.get("parent_slug"),
            )
