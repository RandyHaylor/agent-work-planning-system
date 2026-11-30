"""case_quotes: our quotes inside the GSN argument (build log #116, #120, #124). A quote is written inline on an element
as one standard reference (quote_locator: a Web Annotation SpecificResource with an RFC 5147 line selector), and our
reference library is the core's ReferenceProvider (quote_provider), so reading an element loads its quotes. The
citation list (citation_list) is derived from the elements' inline references whenever one is written: which elements
cite which quote. Verifying them stays in case_verification. Public: QuoteReferenceProvider, case_reference,
citation_of, parse_reference, ElementCitationStoragePort, ElementCitation, element_citations."""
from .citation_list import ElementCitation, ElementCitationStoragePort, element_citations
from .quote_locator import LINES_SYNTAX, SOURCE_PREFIX, case_reference, citation_of, parse_reference
from .quote_provider import QuoteReferenceProvider

__all__ = ["ElementCitation", "ElementCitationStoragePort", "LINES_SYNTAX", "QuoteReferenceProvider",
           "SOURCE_PREFIX", "case_reference", "citation_of", "element_citations", "parse_reference"]
