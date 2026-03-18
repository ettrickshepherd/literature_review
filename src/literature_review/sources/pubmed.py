from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request

from literature_review.config import SourceConfig
from literature_review.models import NormalizedRecord, SearchOutcome
from literature_review.sources.base import SourceAdapter


class PubMedAdapter(SourceAdapter):
    name = "pubmed"
    base_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

    def search(self, source: SourceConfig, query: str, limit: int) -> SearchOutcome:
        api_key = os.environ.get(source.api_key_env, "") if source.api_key_env else ""
        params = {
            "db": "pubmed",
            "term": query,
            "retmax": limit,
            "retmode": "json",
        }
        if api_key:
            params["api_key"] = api_key
        search_url = f"{source.base_url or self.base_url}/esearch.fcgi?{urllib.parse.urlencode(params)}"
        with urllib.request.urlopen(search_url, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
        id_list = data.get("esearchresult", {}).get("idlist", [])
        records = self._fetch_details(source, id_list, api_key)
        total_hits = int(data.get("esearchresult", {}).get("count", len(records)))
        return SearchOutcome(source_name=source.name, query_text=query, total_hits=total_hits, records=records, raw_query=query)

    def _fetch_details(self, source: SourceConfig, pmids: list[str], api_key: str) -> list[NormalizedRecord]:
        if not pmids:
            return []
        post_data = {"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"}
        if api_key:
            post_data["api_key"] = api_key
        request = urllib.request.Request(
            f"{source.base_url or self.base_url}/efetch.fcgi",
            data=urllib.parse.urlencode(post_data).encode("utf-8"),
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            xml = response.read().decode("utf-8", errors="replace")
        time.sleep(source.rate_limit_seconds or (0.1 if api_key else 0.34))
        return self._parse_articles(xml)

    def _parse_articles(self, xml: str) -> list[NormalizedRecord]:
        blocks = re.findall(r"<PubmedArticle>.*?</PubmedArticle>", xml, re.DOTALL)
        records: list[NormalizedRecord] = []
        for block in blocks:
            pmid_match = re.search(r"<PMID[^>]*>(\d+)</PMID>", block)
            if not pmid_match:
                continue
            def extract(tag: str) -> str:
                match = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", block, re.DOTALL)
                return re.sub(r"<[^>]+>", "", match.group(1)).strip() if match else ""
            doi_match = re.search(r'<ArticleId IdType="doi">(.*?)</ArticleId>', block)
            authors = re.findall(r"<Author[^>]*>.*?<LastName>(.*?)</LastName>.*?<ForeName>(.*?)</ForeName>.*?</Author>", block, re.DOTALL)
            abstract_parts = re.findall(r"<AbstractText[^>]*>(.*?)</AbstractText>", block, re.DOTALL)
            year_match = re.search(r"<PubDate>.*?<Year>(\d{4})</Year>", block, re.DOTALL)
            title = extract("ArticleTitle")
            records.append(
                NormalizedRecord(
                    title=title,
                    abstract=" ".join(re.sub(r"<[^>]+>", "", part).strip() for part in abstract_parts).strip() or None,
                    authors=[f"{last}, {first}" for last, first in authors],
                    year=int(year_match.group(1)) if year_match else None,
                    journal=extract("Title") or extract("ISOAbbreviation") or None,
                    source_name=self.name,
                    identifiers={k: v for k, v in {"pmid": pmid_match.group(1), "doi": doi_match.group(1) if doi_match else None}.items() if v},
                    raw_payload={"pmid": pmid_match.group(1)},
                )
            )
        return records
