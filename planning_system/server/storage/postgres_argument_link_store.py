"""postgres_argument_link_store: implements node_argument's ArgumentLinkStoragePort. Table argument_links: the links a
planner adds by hand to the project's GSN argument (build log #124), all four columns the key; `added` keeps their
order."""
from __future__ import annotations

from sqlalchemy import BigInteger, Column, ForeignKey, Identity, Table, Text, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from planning_system.server.domain.node_argument import ArgumentLink, ArgumentLinkStoragePort

from .metadata import METADATA
from .postgres_tree_store import NODES

ARGUMENT_LINKS = Table(
    "argument_links", METADATA,
    Column("project_id", BigInteger, ForeignKey(NODES.c.id), primary_key=True),
    Column("relationship", Text, primary_key=True),
    Column("source", Text, primary_key=True),
    Column("target", Text, primary_key=True),
    Column("added", BigInteger, Identity(), nullable=False),
)


class PostgresArgumentLinkStore(ArgumentLinkStoragePort):
    def __init__(self, conn: Connection):
        self._conn = conn

    def add(self, link):
        self._conn.execute(insert(ARGUMENT_LINKS).values(
            project_id=link.project_id, relationship=link.relationship, source=link.source,
            target=link.target).on_conflict_do_nothing())

    def remove(self, link):
        table = ARGUMENT_LINKS
        return self._conn.execute(delete(table).where(
            table.c.project_id == link.project_id, table.c.relationship == link.relationship,
            table.c.source == link.source, table.c.target == link.target)).rowcount > 0

    def for_project(self, project_id):
        table = ARGUMENT_LINKS
        rows = self._conn.execute(select(table).where(table.c.project_id == project_id).order_by(table.c.added))
        return [ArgumentLink(r.project_id, r.relationship, r.source, r.target) for r in rows]
