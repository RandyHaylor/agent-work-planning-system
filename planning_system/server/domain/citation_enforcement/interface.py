"""CitationEnforcement: the one public interface of citation_enforcement, the deterministic check every content
write, case element and node title passes before anything is stored. Pure checking over ReferenceLibrary."""
from abc import ABC, abstractmethod

from .types import CheckedCitations


class CitationEnforcement(ABC):
    @abstractmethod
    def check_content(self, text: str) -> CheckedCitations:
        """Every citation in text well-formed, resolvable, current and in range; Invalid naming each one that
        isn't."""

    @abstractmethod
    def check_title(self, title: str) -> None:
        """Raises Invalid for an empty, long, cited or sentence-shaped title."""
