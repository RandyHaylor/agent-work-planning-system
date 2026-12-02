"""postgres_knowledge_base_store: implements knowledge_base's KnowledgeBaseStoragePort (roadmap step 12). Tables:
knowledge_bases, knowledge_base_exposures (which projects each is exposed to), knowledge_base_worker_defaults (which
projects' workers see it by default), knowledge_base_node_whitelists (which nodes' whitelists list it; roadmap step 13)
and knowledge_base_pages (nested by parent_id; the text is a reference)."""
from __future__ import annotations

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Identity, Table, Text, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from planning_system.server.domain.knowledge_base import KnowledgeBase, KnowledgeBaseStoragePort, Page

from .metadata import METADATA
from .postgres_reference_store import REFERENCES

KNOWLEDGE_BASES = Table(
    "knowledge_bases", METADATA,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("title", Text, nullable=False),
    Column("summary", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

KNOWLEDGE_BASE_EXPOSURES = Table(
    "knowledge_base_exposures", METADATA,
    Column("kb_id", BigInteger, ForeignKey(KNOWLEDGE_BASES.c.id), primary_key=True),
    Column("project_id", BigInteger, primary_key=True),
)

KNOWLEDGE_BASE_WORKER_DEFAULTS = Table(
    "knowledge_base_worker_defaults", METADATA,
    Column("kb_id", BigInteger, ForeignKey(KNOWLEDGE_BASES.c.id), primary_key=True),
    Column("project_id", BigInteger, primary_key=True),
)

KNOWLEDGE_BASE_NODE_WHITELISTS = Table(
    "knowledge_base_node_whitelists", METADATA,
    Column("kb_id", BigInteger, ForeignKey(KNOWLEDGE_BASES.c.id), primary_key=True),
    Column("node_id", BigInteger, primary_key=True),
)

KNOWLEDGE_BASE_PAGES = Table(
    "knowledge_base_pages", METADATA,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("kb_id", BigInteger, ForeignKey(KNOWLEDGE_BASES.c.id), nullable=False, index=True),
    Column("parent_id", BigInteger, ForeignKey("knowledge_base_pages.id"), nullable=True),
    Column("title", Text, nullable=False),
    Column("summary", Text, nullable=False),
    Column("reference_id", Text, ForeignKey(REFERENCES.c.id), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)


class PostgresKnowledgeBaseStore(KnowledgeBaseStoragePort):
    def __init__(self, conn: Connection):
        self._conn = conn

    def add_knowledge_base(self, title, summary, created_at):
        kb_id = self._conn.execute(KNOWLEDGE_BASES.insert().values(
            title=title, summary=summary, created_at=created_at).returning(KNOWLEDGE_BASES.c.id)).scalar_one()
        return KnowledgeBase(kb_id, title, summary)

    def get_knowledge_base(self, kb_id):
        row = self._conn.execute(select(KNOWLEDGE_BASES).where(KNOWLEDGE_BASES.c.id == kb_id)).first()
        return None if row is None else self._knowledge_base(row)

    def all_knowledge_bases(self):
        rows = self._conn.execute(select(KNOWLEDGE_BASES).order_by(KNOWLEDGE_BASES.c.id))
        return [self._knowledge_base(row) for row in rows]

    def set_exposed(self, kb_id, project_id, exposed):
        table = KNOWLEDGE_BASE_EXPOSURES
        if exposed:
            self._conn.execute(insert(table).values(kb_id=kb_id, project_id=project_id).on_conflict_do_nothing())
        else:
            self._conn.execute(delete(table).where(table.c.kb_id == kb_id, table.c.project_id == project_id))

    def set_worker_default(self, kb_id, project_id, on):
        table = KNOWLEDGE_BASE_WORKER_DEFAULTS
        if on:
            self._conn.execute(insert(table).values(kb_id=kb_id, project_id=project_id).on_conflict_do_nothing())
        else:
            self._conn.execute(delete(table).where(table.c.kb_id == kb_id, table.c.project_id == project_id))

    def set_node_whitelist(self, node_id, kb_ids):
        table = KNOWLEDGE_BASE_NODE_WHITELISTS
        self._conn.execute(delete(table).where(table.c.node_id == node_id))
        if kb_ids:
            self._conn.execute(insert(table), [{"kb_id": kb_id, "node_id": node_id} for kb_id in kb_ids])

    def add_page(self, kb_id, parent_id, title, summary, reference_id, updated_at):
        page_id = self._conn.execute(KNOWLEDGE_BASE_PAGES.insert().values(
            kb_id=kb_id, parent_id=parent_id, title=title, summary=summary, reference_id=reference_id,
            updated_at=updated_at).returning(KNOWLEDGE_BASE_PAGES.c.id)).scalar_one()
        return Page(page_id, kb_id, parent_id, title, summary, reference_id, updated_at)

    def save_page(self, page):
        table = KNOWLEDGE_BASE_PAGES
        self._conn.execute(table.update().where(table.c.id == page.id).values(
            parent_id=page.parent_id, title=page.title, summary=page.summary, reference_id=page.reference_id,
            updated_at=page.updated_at))

    def get_page(self, page_id):
        row = self._conn.execute(select(KNOWLEDGE_BASE_PAGES).where(KNOWLEDGE_BASE_PAGES.c.id == page_id)).first()
        return None if row is None else _page(row)

    def pages(self, kb_id):
        table = KNOWLEDGE_BASE_PAGES
        return [_page(row) for row in self._conn.execute(select(table).where(table.c.kb_id == kb_id)
                                                         .order_by(table.c.id))]

    def _knowledge_base(self, row) -> KnowledgeBase:
        return KnowledgeBase(row.id, row.title, row.summary, self._ids(KNOWLEDGE_BASE_EXPOSURES.c.project_id, row.id),
                             self._ids(KNOWLEDGE_BASE_WORKER_DEFAULTS.c.project_id, row.id),
                             self._ids(KNOWLEDGE_BASE_NODE_WHITELISTS.c.node_id, row.id))

    def _ids(self, column, kb_id) -> frozenset:
        return frozenset(self._conn.execute(select(column).where(column.table.c.kb_id == kb_id)).scalars())


def _page(row) -> Page:
    return Page(row.id, row.kb_id, row.parent_id, row.title, row.summary, row.reference_id, row.updated_at)
