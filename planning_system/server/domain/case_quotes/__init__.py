"""case_quotes: our quotes inside assurance cases (build log #116). A quote is written inline in the case as one
standard reference (quote_locator: a Web Annotation SpecificResource with an RFC 5147 line selector), and our
reference library is the core's ReferenceProvider (quote_provider), so reading a case loads its quotes. Verifying
them stays in case_verification. Public: QuoteReferenceProvider, case_reference, citation_of, parse_reference."""
from .quote_locator import LINES_SYNTAX, SOURCE_PREFIX, case_reference, citation_of, parse_reference
from .quote_provider import QuoteReferenceProvider

__all__ = ["LINES_SYNTAX", "QuoteReferenceProvider", "SOURCE_PREFIX", "case_reference", "citation_of",
           "parse_reference"]
