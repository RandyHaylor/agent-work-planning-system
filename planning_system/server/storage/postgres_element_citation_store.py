"""postgres_element_citation_store: the element citation list (build log #120, per node element since #124), table
element_citations: one row per (project, element, reference id, line range), with the node the element is on.
reference_id is a foreign key to references, so the database refuses a citation of a reference that does not exist,
and is indexed for "which elements cite X"; node_id is a foreign key to nodes."""
from __future__ import annotations

from sqlalchemy import BigInteger, Column, ForeignKey, Index, Integer, Table, Text, delete, insert, select
from sqlalchemy.engine import Connection

from planning_system.server.domain.case_quotes import ElementCitation, ElementCitationStoragePort
from planning_system.server.domain.references import Citation

from .metadata import METADATA
from .postgres_reference_store import REFERENCES
from .postgres_tree_store import NODES

ELEMENT_CITATIONS = Table(
    "element_citations", METADATA,
    Column("project_id", BigInteger, ForeignKey(NODES.c.id), primary_key=True),
    Column("element_id", Text, primary_key=True),
    Column("reference_id", Text, ForeignKey(REFERENCES.c.id), primary_key=True),
    Column("start_line", Integer, primary_key=True),
    Column("end_line", Integer, primary_key=True),
    Column("node_id", BigInteger, ForeignKey(NODES.c.id), nullable=False),
    Index("ix_element_citations_reference_id", "reference_id"),
)


class PostgresElementCitationStore(ElementCitationStoragePort):
    def __init__(self, conn: Connection):
        self._conn = conn

    def replace(self, project_id, element_id, citations):
        table = ELEMENT_CITATIONS
        self._conn.execute(delete(table).where(table.c.project_id == project_id, table.c.element_id == element_id))
        if citations:
            self._conn.execute(insert(table), [
                {"project_id": project_id, "node_id": c.node_id, "element_id": element_id,
                 "reference_id": c.citation.reference_id, "start_line": c.citation.start_line,
                 "end_line": c.citation.end_line} for c in citations])

    def citing(self, reference_id):
        return self._rows(ELEMENT_CITATIONS.c.reference_id == reference_id)

    def for_project(self, project_id):
        return self._rows(ELEMENT_CITATIONS.c.project_id == project_id)

    def _rows(self, condition):
        table = ELEMENT_CITATIONS
        query = select(table).where(condition).order_by(table.c.project_id, table.c.element_id, table.c.reference_id,
                                                        table.c.start_line, table.c.end_line)
        return [ElementCitation(r.project_id, r.node_id, r.element_id,
                                Citation(r.reference_id, r.start_line, r.end_line))
                for r in self._conn.execute(query)]
