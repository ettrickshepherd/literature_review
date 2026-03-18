from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from literature_review.config import SourceConfig
from literature_review.models import NormalizedRecord, SearchOutcome
from literature_review.sources.base import SourceAdapter


class CrossrefAdapter(SourceAdapter):
    name = "crossref"
    base_url = "https://api.crossref.org/works"

    def search(self, source: SourceConfig, query: str, limit: int) -> SearchOutcome:
        params = {"query.bibliographic": query, "rows": min(limit, 100)}
        url = f"{source.base_url or self.base_url}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, headers={"User-Agent": "literature-review-framework/0.1"})
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
        time.sleep(source.rate_limit_seconds or 0.2)
        items = data.get("message", {}).get("items", [])
        records: list[NormalizedRecord] = []
        for item in items:
            title = " ".join(item.get("title") or []).strip()
            abstract = item.get("abstract")
            if abstract:
                abstract = abstract.replace("<jats:p>", " ").replace("</jats:p>", " ")
            author_names = []
            for author in item.get("author", []) or []:
                given = author.get("given", "")
                family = author.get("family", "")
                full_name = " ".join(part for part in [given, family] if part).strip()
                if full_name:
                    author_names.append(full_name)
            year = None
            date_parts = item.get("issued", {}).get("date-parts", [])
            if date_parts and date_parts[0]:
                year = date_parts[0][0]
            records.append(
                NormalizedRecord(
                    title=title,
                    abstract=abstract,
                    authors=author_names,
                    year=year,
                    journal=(item.get("container-title") or [None])[0],
                    source_name=self.name,
                    source_url=item.get("URL"),
                    identifiers={"doi": item.get("DOI")} if item.get("DOI") else {},
                    raw_payload=item,
                )
            )
        total_hits = data.get("message", {}).get("total-results")
        return SearchOutcome(source_name=source.name, query_text=query, total_hits=total_hits, records=records, raw_query=query)
