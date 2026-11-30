"""case_quotes: our quotes inside assurance cases (build log #116, #120). A quote is written inline in the case as one
standard reference (quote_locator: a Web Annotation SpecificResource with an RFC 5147 line selector), and our
reference library is the core's ReferenceProvider (quote_provider), so reading a case loads its quotes. The
citation list (citation_list) is derived from the inline references on every save: which elements cite which
quote. Verifying them stays in case_verification. Public: QuoteReferenceProvider, case_reference, citation_of,
parse_reference, CaseCitationStoragePort, CitationListedCaseStore, ElementCitation, element_citations."""
from .citation_list import CaseCitationStoragePort, CitationListedCaseStore, ElementCitation, element_citations
from .quote_locator import LINES_SYNTAX, SOURCE_PREFIX, case_reference, citation_of, parse_reference
from .quote_provider import QuoteReferenceProvider

__all__ = ["CaseCitationStoragePort", "CitationListedCaseStore", "ElementCitation", "LINES_SYNTAX",
           "QuoteReferenceProvider", "SOURCE_PREFIX", "case_reference", "citation_of", "element_citations",
           "parse_reference"]
