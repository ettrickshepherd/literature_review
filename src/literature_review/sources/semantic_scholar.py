from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request

from literature_review.config import SourceConfig
from literature_review.models import NormalizedRecord, SearchOutcome
from literature_review.sources.base import SourceAdapter


class SemanticScholarAdapter(SourceAdapter):
    name = "semantic_scholar"
    base_url = "https://api.semanticscholar.org/graph/v1/paper/search"

    def search(self, source: SourceConfig, query: str, limit: int) -> SearchOutcome:
        params = {
            "query": query,
            "limit": min(limit, 100),
            "offset": 0,
            "fields": "paperId,title,abstract,authors,year,venue,externalIds,url,openAccessPdf",
        }
        headers = {"User-Agent": "literature-review-framework/0.1"}
        if source.api_key_env and os.environ.get(source.api_key_env):
            headers["x-api-key"] = os.environ[source.api_key_env]
        url = f"{source.base_url or self.base_url}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
        time.sleep(source.rate_limit_seconds or 1.0)
        records = []
        for item in data.get("data", []):
            external_ids = item.get("externalIds") or {}
            open_access_pdf = item.get("openAccessPdf") or {}
            records.append(
                NormalizedRecord(
                    title=item.get("title", "").strip(),
                    abstract=item.get("abstract") or None,
                    authors=[author.get("name", "") for author in item.get("authors", []) if author.get("name")],
                    year=item.get("year"),
                    journal=item.get("venue") or None,
                    source_name=self.name,
                    source_url=item.get("url"),
                    full_text_url=open_access_pdf.get("url"),
                    identifiers={k: v for k, v in {"semantic_scholar": item.get("paperId"), "doi": external_ids.get("DOI"), "pmid": external_ids.get("PubMed")}.items() if v},
                    raw_payload=item,
                )
            )
        return SearchOutcome(
            source_name=source.name,
            query_text=query,
            total_hits=data.get("total"),
            records=records,
            raw_query=query,
        )
