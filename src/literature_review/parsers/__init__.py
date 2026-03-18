from literature_review.parsers.base import ParserAdapter
from literature_review.parsers.landingai_ade import LandingAIADEParser
from literature_review.parsers.opendataloader_pdf import OpenDataLoaderPDFParser
from literature_review.parsers.pypdf_parser import PyPDFParser


def get_parser_adapter(parser_type: str) -> ParserAdapter:
    registry = {
        "pypdf": PyPDFParser,
        "opendataloader_pdf": OpenDataLoaderPDFParser,
        "landingai_ade": LandingAIADEParser,
    }
    try:
        return registry[parser_type]()
    except KeyError as exc:
        raise ValueError(f"Unknown parser adapter: {parser_type}") from exc
