"""QuoteReferenceProvider: our reference library as the assurance_case core's ReferenceProvider (build log #116).
A case reference names a quote (lines of a stored user exchange or document); reading it loads the quoted lines,
following a superseded reference to its newest version like every review packet does."""
from __future__ import annotations

from assurance_case import Reference, ReferenceProvider
from planning_system.errors import DomainError
from planning_system.server.domain.content_review import resolve_citation
from planning_system.server.domain.references import format_citation

from .quote_locator import citation_of


class QuoteReferenceProvider(ReferenceProvider):
    def __init__(self, references):
        self._references = references

    def resolved_citation(self, reference: Reference):
        """The quote as review packets carry it (content_review ResolvedCitation: origin, lines, context)."""
        return resolve_citation(self._references, citation_of(reference))

    def resolve(self, reference):
        return self.resolved_citation(reference).quoted_text

    def is_current(self, reference):
        try:
            return not self._references.get(citation_of(reference).reference_id, follow_superseded=False).superseded_by
        except DomainError:                  # unknown or not ours: nothing current to read
            return False

    def describe(self, reference):
        try:
            return format_citation(citation_of(reference))
        except DomainError:
            return reference.locator()
