"""citation_checker (private): parse -> resolve -> range -> self-citation over ReferenceLibrary; every problem is
collected so every bad citation is reported in one message."""
from __future__ import annotations

import re
from typing import Optional

from planning_system.errors import Invalid, NotFound
from planning_system.server.domain.references.citation_syntax import citations_in, format_citation
from planning_system.server.domain.references import ReferenceLibrary
from planning_system.server.domain.references import AgentId, Citation

from .self_citation import SelfCitationRule

# bracketed text that looks like a citation (a reference or temp id, then ":"); ids are ref-/tmp- (log #39)
_CITATION_LIKE = re.compile(r"\[(?:ref|tmp)-[^\]\s]*\]")
TEMP_PREFIX = "tmp-"


class CitationChecker:
    def __init__(self, references: ReferenceLibrary, self_citation: SelfCitationRule):
        self._references = references
        self._self_citation = self_citation

    def parse(self, text: str) -> tuple[Citation, ...]:
        citations = tuple(citations_in(text))
        well_formed = {format_citation(c) for c in citations}
        for found in _CITATION_LIKE.findall(text):
            if found not in well_formed:
                raise Invalid(f'malformed citation "{found}": expected [reference-id:start-end]')
        return citations

    def check_resolvable(self, citations: tuple[Citation, ...], citer: Optional[AgentId] = None) -> None:
        """Invalid naming every unresolvable, superseded, out-of-range or self-written citation."""
        problems = [problem for problem in (self._check_one(c, citer) for c in citations) if problem]
        if problems:
            raise Invalid("; ".join(problems))

    def _check_one(self, citation: Citation, citer: Optional[AgentId]) -> str:
        ref_id, shown = citation.reference_id, format_citation(citation)
        try:
            ref = self._references.get(ref_id, follow_superseded=False)
        except NotFound:
            if ref_id.startswith(TEMP_PREFIX):
                return (f"{ref_id} is a temp cache item: cite it first (planning cite {ref_id} START END) "
                        "and use the returned reference id")
            return f"reference {ref_id} does not exist"
        if ref.superseded_by:
            return f"{ref_id} is superseded by {ref.superseded_by}; cite {ref.superseded_by}"
        line_count = len(ref.text.splitlines())
        if not 1 <= citation.start_line <= citation.end_line <= line_count:
            return (f"{shown}: lines {citation.start_line}-{citation.end_line} are out of range; "
                    f"{ref_id} has {line_count} lines (1-{line_count})")
        return self._self_citation.problem(ref, citer)
