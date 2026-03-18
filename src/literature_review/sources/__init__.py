from literature_review.sources.base import SourceAdapter
from literature_review.sources.crossref import CrossrefAdapter
from literature_review.sources.manual import ManualAdapter
from literature_review.sources.openalex import OpenAlexAdapter
from literature_review.sources.pubmed import PubMedAdapter
from literature_review.sources.semantic_scholar import SemanticScholarAdapter


def get_source_adapter(source_type: str) -> SourceAdapter:
    registry = {
        "manual": ManualAdapter,
        "pubmed": PubMedAdapter,
        "semantic_scholar": SemanticScholarAdapter,
        "crossref": CrossrefAdapter,
        "openalex": OpenAlexAdapter,
    }
    try:
        return registry[source_type]()
    except KeyError as exc:
        raise ValueError(f"Unknown source adapter: {source_type}") from exc
