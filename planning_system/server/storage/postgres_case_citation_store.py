"""postgres_case_citation_store: the case citation list (build log #120), table case_citations: one row per (case,
element, reference id, line range). case_id is a foreign key to assurance_cases, reference_id to references, so the
database refuses a citation of a reference that does not exist; reference_id is indexed for "which elements cite X".
The case's subject is read from assurance_cases, not copied."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Index, Integer, Table, Text, delete, insert, select
from sqlalchemy.engine import Connection

from planning_system.server.domain.case_quotes import CaseCitationStoragePort, ElementCitation
from planning_system.server.domain.references import Citation

from .metadata import METADATA
from .postgres_case_store import ASSURANCE_CASES
from .postgres_reference_store import REFERENCES

CASE_CITATIONS = Table(
    "case_citations", METADATA,
    Column("case_id", Text, ForeignKey(ASSURANCE_CASES.c.id, ondelete="CASCADE"), primary_key=True),
    Column("element_id", Text, primary_key=True),
    Column("reference_id", Text, ForeignKey(REFERENCES.c.id), primary_key=True),
    Column("start_line", Integer, primary_key=True),
    Column("end_line", Integer, primary_key=True),
    Index("ix_case_citations_reference_id", "reference_id"),
)


class PostgresCaseCitationStore(CaseCitationStoragePort):
    def __init__(self, conn: Connection):
        self._conn = conn

    def replace(self, case_id, citations):
        self._conn.execute(delete(CASE_CITATIONS).where(CASE_CITATIONS.c.case_id == case_id))
        if citations:
            self._conn.execute(insert(CASE_CITATIONS), [
                {"case_id": case_id, "element_id": c.element_id, "reference_id": c.citation.reference_id,
                 "start_line": c.citation.start_line, "end_line": c.citation.end_line} for c in citations])

    def citing(self, reference_id):
        return self._rows(CASE_CITATIONS.c.reference_id == reference_id)

    def for_subjects(self, subjects):
        subjects = list(subjects)
        return self._rows(ASSURANCE_CASES.c.subject.in_(subjects)) if subjects else []

    def _rows(self, condition):
        query = (select(CASE_CITATIONS, ASSURANCE_CASES.c.subject)
                 .join(ASSURANCE_CASES, ASSURANCE_CASES.c.id == CASE_CITATIONS.c.case_id).where(condition)
                 .order_by(ASSURANCE_CASES.c.subject, CASE_CITATIONS.c.element_id, CASE_CITATIONS.c.reference_id,
                           CASE_CITATIONS.c.start_line, CASE_CITATIONS.c.end_line))
        return [ElementCitation(r.case_id, r.subject, r.element_id,
                                Citation(r.reference_id, r.start_line, r.end_line))
                for r in self._conn.execute(query)]
