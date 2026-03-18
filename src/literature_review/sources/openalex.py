from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from literature_review.config import SourceConfig
from literature_review.models import NormalizedRecord, SearchOutcome
from literature_review.sources.base import SourceAdapter


class OpenAlexAdapter(SourceAdapter):
    name = "openalex"
    base_url = "https://api.openalex.org/works"

    def search(self, source: SourceConfig, query: str, limit: int) -> SearchOutcome:
        params = {"search": query, "per-page": min(limit, 100), "mailto": source.extra.get("mailto", "")}
        url = f"{source.base_url or self.base_url}?{urllib.parse.urlencode(params)}"
        with urllib.request.urlopen(url, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
        time.sleep(source.rate_limit_seconds or 0.2)
        results = data.get("results", [])
        records: list[NormalizedRecord] = []
        for item in results:
            authors = []
            for authorship in item.get("authorships", []) or []:
                author = authorship.get("author") or {}
                if author.get("display_name"):
                    authors.append(author["display_name"])
            abstract_index = item.get("abstract_inverted_index") or {}
            abstract = None
            if abstract_index:
                words = []
                for token, positions in abstract_index.items():
                    for position in positions:
                        while len(words) <= position:
                            words.append("")
                        words[position] = token
                abstract = " ".join(word for word in words if word).strip() or None
            doi = item.get("doi")
            if isinstance(doi, str) and doi.startswith("https://doi.org/"):
                doi = doi.removeprefix("https://doi.org/")
            records.append(
                NormalizedRecord(
                    title=item.get("display_name", "").strip(),
                    abstract=abstract,
                    authors=authors,
                    year=item.get("publication_year"),
                    journal=((item.get("primary_location") or {}).get("source") or {}).get("display_name"),
                    source_name=self.name,
                    source_url=item.get("id"),
                    full_text_url=((item.get("primary_location") or {}).get("pdf_url")),
                    identifiers={k: v for k, v in {"openalex": item.get("id"), "doi": doi}.items() if v},
                    raw_payload=item,
                )
            )
        return SearchOutcome(source_name=source.name, query_text=query, total_hits=data.get("meta", {}).get("count"), records=records, raw_query=query)
