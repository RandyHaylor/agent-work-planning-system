"""citation_enforcement: citations in written text are well-formed, resolvable, current, in range and not the citer's
own text; titles make no claims. Whether text is backed by its citations is the reviewer's call (build log #106).
Public: CitationEnforcement (ABC), CitationEnforcementService, TextAuthors (port), CheckedCitations,
MAX_TITLE_LENGTH."""
from .citation_enforcement import CitationEnforcementService
from .interface import CitationEnforcement
from .ports import TextAuthors
from .types import CheckedCitations, MAX_TITLE_LENGTH

__all__ = ["CheckedCitations", "CitationEnforcement", "CitationEnforcementService", "MAX_TITLE_LENGTH", "TextAuthors"]
