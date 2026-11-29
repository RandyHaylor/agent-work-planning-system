"""Types for citation_enforcement."""
from dataclasses import dataclass

from planning_system.server.domain.references import Citation

MAX_TITLE_LENGTH = 50


@dataclass(frozen=True)
class CheckedCitations:
    """The citations a written text passed the check with."""
    citations: tuple[Citation, ...]
