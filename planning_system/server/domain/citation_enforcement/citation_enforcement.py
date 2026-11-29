"""CitationEnforcementService: the write-time citation check; composes citation_checker and title_rules.
Citation hygiene only (well-formed, resolvable, in range, not superseded); whether the text is backed by what it
cites is the reviewer's call, never a rule keyed on a label the writer picks (build log #106)."""
from __future__ import annotations

from planning_system.server.domain.references import ReferenceLibrary

from . import title_rules
from .citation_checker import CitationChecker
from .interface import CitationEnforcement
from .types import CheckedCitations


class CitationEnforcementService(CitationEnforcement):
    def __init__(self, references: ReferenceLibrary):
        self._checker = CitationChecker(references)

    def check_content(self, text):
        citations = self._checker.parse(text)
        self._checker.check_resolvable(citations)
        return CheckedCitations(citations)

    def check_title(self, title):
        title_rules.check_title(title)
