"""CitationEnforcement: the one public interface of citation_enforcement, the deterministic check every content
write, case element and node title passes before anything is stored. Pure checking over ReferenceLibrary and who
wrote each node text (TextAuthors)."""
from abc import ABC, abstractmethod
from typing import Optional

from .types import CheckedCitations


class CitationEnforcement(ABC):
    @abstractmethod
    def check_content(self, text: str, citer: Optional[str] = None) -> CheckedCitations:
        """Every citation in text well-formed, resolvable, current and in range, and none of it text citer wrote
        itself (node text it authored, agent_text it said; captured commits, files and runs are fine). citer None:
        an admin write, exempt from the self-citation rule. Invalid naming each citation that fails."""

    @abstractmethod
    def check_title(self, title: str) -> None:
        """Raises Invalid for an empty, long, cited or sentence-shaped title."""
