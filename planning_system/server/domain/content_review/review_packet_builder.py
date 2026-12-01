"""review_packet_builder (private): one review record -> a packet with everything a reviewer needs resolved and
inlined (SoT's "no Read needed" pattern), so a reviewer needs no tools. What an element is (its statement, the
references in its evidence scope, the claims it relies on, its GSN type and neighbours) comes from the subject reader the ledger was given
(the verification wrapper), so this module knows nothing of GSN.
- element: the statement and every quote in its evidence scope. A citation of a superseded reference is resolved to
  the newest version, the range mapped with difflib.
- supersede (build log #100): the statement and its quotes AS CITED (not followed to the newer version), then the
  newer reference: a user quote as `subject` (the newer statement as cited in the project); a document as, for each
  citation of the older copy, the old lines and the diff-matched lines in the newer copy, plus the whole newer copy.
- quote_check (supersede spec 2, change (a)): the new user statement as cited, and every OTHER user quote cited
  anywhere in the project."""
from __future__ import annotations

from typing import Callable, Optional

from planning_system.errors import DomainError
from planning_system.server.domain.references.citation_syntax import slice_lines
from planning_system.server.domain.references import (ORIGIN_PROPOSAL_RESPONSE, ORIGIN_USER_EXCHANGE, Citation,
                                                      map_line_range, provenance_line)

from .types import (TARGET_ELEMENT, TARGET_GAP_CHECK, TARGET_QUOTE_CHECK, TARGET_SUPERSEDE, Comparison, ResolvedCitation,
                    ReviewPacket, ReviewRecord, ReviewSubject)

USER_ORIGINS = (ORIGIN_USER_EXCHANGE, ORIGIN_PROPOSAL_RESPONSE)


class ReviewPacketBuilder:
    def __init__(self, references, tree, subjects: Callable[[ReviewRecord], ReviewSubject],
                 project_citations: Callable, task_briefs: Optional[Callable[[int], str]] = None):
        """subjects: record -> what it is about; project_citations: project id -> every citation in the project;
        task_briefs: node id -> the worker brief (gap checks)."""
        self._references, self._tree = references, tree
        self._subjects, self._project_citations = subjects, project_citations
        self._task_briefs = task_briefs
        self._builders = {TARGET_ELEMENT: self._element_packet, TARGET_SUPERSEDE: self._supersede_packet,
                          TARGET_QUOTE_CHECK: self._quote_check_packet, TARGET_GAP_CHECK: self._gap_check_packet}

    def build(self, record: ReviewRecord) -> ReviewPacket:
        return self._builders[record.target_kind](record)

    def _element_packet(self, record: ReviewRecord) -> ReviewPacket:
        subject = self._subjects(record)
        return self._packet(record, subject, tuple(self._resolve(c) for c in subject.citations), TARGET_ELEMENT)

    def _supersede_packet(self, record: ReviewRecord) -> ReviewPacket:
        subject = self._subjects(record)
        as_cited = tuple(resolve_citation(self._references, c, follow_superseded=False) for c in subject.citations)
        new_id = record.against_reference_id
        new = self._references.get(new_id, follow_superseded=False)
        if new.origin in USER_ORIGINS:
            return self._packet(record, subject, as_cited, TARGET_SUPERSEDE, against_reference_id=new_id,
                                subject=self._newer_statement(record))
        old_text = self._text(record.replaces_reference_id)
        comparisons = tuple(self._compare(c, old_text, new.text) for c in subject.citations
                            if c.reference_id == record.replaces_reference_id)
        return self._packet(record, subject, as_cited, TARGET_SUPERSEDE, against_reference_id=new_id,
                            against_text=new.text, comparisons=comparisons)

    @staticmethod
    def _packet(record, about: ReviewSubject, citations, kind, **extra) -> ReviewPacket:
        return ReviewPacket(record.id, about.node_title, about.node_context_summary, about.claim_text,
                            citations, kind, element_id=about.element_id, element_type=about.element_type,
                            structure=about.structure, judge_type=about.judge_type, relies_on=about.relies_on,
                            check=about.check, context=about.context, **extra)

    def _newer_statement(self, record: ReviewRecord) -> ResolvedCitation:
        """The newer user quote as cited in the project (its first citation); the whole entry if none cites it."""
        cited = next((c.citation for c in self._project_citations(record.project_id)
                      if c.citation.reference_id == record.against_reference_id), None)
        if cited is None:
            count = max(1, len(self._text(record.against_reference_id).splitlines()))
            cited = Citation(record.against_reference_id, count, count)
        return self._resolve(cited)

    def _quote_check_packet(self, record: ReviewRecord) -> ReviewPacket:
        node = self._tree.get(record.node_id)
        new_id = record.against_reference_id
        subject = next((self._resolve(c.citation) for c in self._project_citations(record.project_id)
                        if c.content_reference_id == record.content_reference_id
                        and c.citation.reference_id == new_id), None)
        earlier, seen = [], set()
        for cited in self._project_citations(record.project_id):
            citation = cited.citation
            if citation.reference_id == new_id or citation in seen:
                continue
            seen.add(citation)
            ref = self._references.get(citation.reference_id, follow_superseded=False)
            if ref.origin in USER_ORIGINS and not ref.superseded_by:
                earlier.append(self._resolve(citation))
        return ReviewPacket(record.id, node.title, node.context_summary, "", tuple(earlier), TARGET_QUOTE_CHECK,
                            against_reference_id=new_id, subject=subject)

    def _gap_check_packet(self, record: ReviewRecord) -> ReviewPacket:
        """The worker brief as it is now (roadmap step 12): exactly what the worker would be shown of its task."""
        if self._task_briefs is None:
            raise DomainError("gap checks need the worker briefs; this ledger was built without them")
        node = self._tree.get(record.node_id)
        return ReviewPacket(record.id, node.title, node.context_summary, self._task_briefs(record.node_id), (),
                            TARGET_GAP_CHECK)

    def _text(self, reference_id) -> str:
        return self._references.get(reference_id, follow_superseded=False).text

    def _resolve(self, citation: Citation) -> ResolvedCitation:
        return resolve_citation(self._references, citation)

    @staticmethod
    def _compare(citation: Citation, old_text: str, new_text: str) -> Comparison:
        old = slice_lines(old_text, citation.start_line, citation.end_line)
        mapped = map_line_range(old_text, new_text, citation.start_line, citation.end_line)
        if mapped.start is None:
            return Comparison(citation, old, "", None, None)
        return Comparison(citation, old, slice_lines(new_text, mapped.start, mapped.end), mapped.start, mapped.end)


def resolve_citation(references, citation: Citation, follow_superseded: bool = True) -> ResolvedCitation:
    try:
        ref = references.get(citation.reference_id, follow_superseded=False)
        start, end, note = citation.start_line, citation.end_line, ""
        if ref.superseded_by and follow_superseded:     # read the newest version
            current = references.get(ref.id, follow_superseded=True)
            mapped = map_line_range(ref.text, current.text, start, end)
            if mapped.start is None:
                return ResolvedCitation(citation, current.origin,
                                        f"(superseded by {current.id}: the cited lines are gone from it)", "", "",
                                        provenance_line(current))
            ref, start, end = current, mapped.start, mapped.end
            note = f"(superseded by {current.id}; lines {start}-{end} of it) "
        quoted = note + slice_lines(ref.text, start, end)
    except DomainError as error:            # checked at write time; kept visible if it broke since
        return ResolvedCitation(citation, "unresolvable", f"UNRESOLVABLE: {error}", "", "")
    lines = ref.text.splitlines()
    # a stored user exchange is "<pre_text>\n<user message>": what precedes the quote is the agent's context and
    # the rest is the user's input; the two are kept apart so a reviewer never reads the agent's text as the user's
    if ref.origin == ORIGIN_USER_EXCHANGE:
        pre_text, full_text = "\n".join(lines[:start - 1]), "\n".join(lines[start - 1:])
    else:
        pre_text, full_text = "", ref.text if ref.origin in USER_ORIGINS else ""
    said_at = ref.said_at().isoformat() if ref.origin in USER_ORIGINS else ""
    return ResolvedCitation(citation, ref.origin, quoted, pre_text, full_text, provenance_line(ref), said_at)
