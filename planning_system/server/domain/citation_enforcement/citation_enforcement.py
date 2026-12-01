"""CitationEnforcementService: the write-time citation check; composes citation_checker and title_rules.
Citation hygiene only (well-formed, resolvable, in range, not superseded, not the citer's own text); whether the text
is backed by what it cites is the reviewer's call, never a rule keyed on a label the writer picks (build log #106)."""
from __future__ import annotations

from planning_system.server.domain.references import ReferenceLibrary

from . import title_rules
from .citation_checker import CitationChecker
from .interface import CitationEnforcement
from .ports import TextAuthors
from .self_citation import SelfCitationRule
from .types import CheckedCitations


class CitationEnforcementService(CitationEnforcement):
    def __init__(self, references: ReferenceLibrary, authors: TextAuthors):
        self._checker = CitationChecker(references, SelfCitationRule(authors))

    def check_content(self, text, citer=None):
        citations = self._checker.parse(text)
        self._checker.check_resolvable(citations, citer)
        return CheckedCitations(citations)

    def check_title(self, title):
        title_rules.check_title(title)
