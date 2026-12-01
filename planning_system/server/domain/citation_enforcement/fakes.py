"""Test support: FakeCitationEnforcement, a compact one-function version of the same rules (contract
tests run against it and the real one); consumers use it to test the check's wiring."""
from __future__ import annotations

import re

from planning_system.errors import Invalid, NotFound
from planning_system.server.domain.references.citation_syntax import citations_in

from .interface import CitationEnforcement
from .types import MAX_TITLE_LENGTH, CheckedCitations

_LOOKS_LIKE = re.compile(r"\[(?:ref|tmp)-[^\]]*\]")


class FakeCitationEnforcement(CitationEnforcement):
    def __init__(self, references, authors):
        self._references = references
        self._authors = authors

    def check_content(self, text, citer=None):
        citations = citations_in(text)
        good = {f"[{c.reference_id}:{c.start_line}-{c.end_line}]" for c in citations}
        for found in _LOOKS_LIKE.findall(text):
            if found not in good:
                raise Invalid(f'malformed citation "{found}": expected [reference-id:start-end]')
        problems = []
        for c in citations:
            try:
                ref = self._references.get(c.reference_id, follow_superseded=False)
            except NotFound:
                problems.append(f"{c.reference_id} is a temp cache item: planning cite it first"
                                if c.reference_id.startswith("tmp-") else f"reference {c.reference_id} does not exist")
                continue
            if ref.superseded_by:
                problems.append(f"{ref.id} is superseded by {ref.superseded_by}; cite {ref.superseded_by}")
                continue
            count = len(ref.text.splitlines())
            if not 1 <= c.start_line <= c.end_line <= count:
                problems.append(f"lines {c.start_line}-{c.end_line} of {ref.id} are out of range (1-{count})")
            elif citer is not None and ref.origin == "node" and citer in self._authors.text_authors(ref.id):
                problems.append(f"{ref.id} is node text you wrote; cite what others wrote")
            elif citer is not None and ref.origin == "agent_text" and ref.metadata.get("agent_id") == citer:
                problems.append(f"{ref.id} is your own words; cite what others wrote")
        if problems:
            raise Invalid("; ".join(problems))
        return CheckedCitations(tuple(citations))

    def check_title(self, title):
        stripped = title.strip()
        if not stripped or len(stripped) > MAX_TITLE_LENGTH or citations_in(stripped) \
                or stripped[-1] in ".!?":
            raise Invalid(f"title {title!r} must be a short noun phrase (1-{MAX_TITLE_LENGTH} chars, no citation, "
                          "not a sentence)")
