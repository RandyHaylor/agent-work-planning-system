"""postgres_tree_store: implements project_tree's TreeStoragePort. Declares nodes, node_dependencies
and node_content. Never opens or commits a transaction; there is no delete."""
from __future__ import annotations

import dataclasses

from sqlalchemy import (JSON, BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, Table, Text)
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from planning_system.server.domain.project_tree import TreeStoragePort
from planning_system.server.domain.project_tree import ElementFields, Node, NodeContent

from .metadata import METADATA

NODES = Table(
    "nodes", METADATA,
    Column("id", BigInteger, primary_key=True),
    Column("parent_id", BigInteger, ForeignKey("nodes.id"), nullable=True, index=True),
    Column("position", Integer, nullable=False),
    Column("title", Text, nullable=False),
    Column("level_label", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("labels", JSON, nullable=False),
    Column("context_summary", Text, nullable=False),
    Column("last_verified", DateTime(timezone=True), nullable=False),
    # depends_on None means "the previous sibling"; an explicit list (even empty) is in node_dependencies
    Column("depends_on_explicit", Boolean, nullable=False, default=False),
    Column("assignee", Text, nullable=True),
    Column("branch", Text, nullable=True),
    Column("goal_statement", Text, nullable=False, server_default=""),   # the node's GSN Goal (build log #124)
    Column("preset", Text, nullable=True),          # the worker's rules preset; null = default (build log #171)
)

NODE_DEPENDENCIES = Table(
    "node_dependencies", METADATA,
    Column("node_id", BigInteger, ForeignKey("nodes.id"), primary_key=True),
    Column("depends_on_id", BigInteger, ForeignKey("nodes.id"), primary_key=True),
    Column("ordinal", Integer, nullable=False),
)

NODE_CONTENT = Table(
    "node_content", METADATA,
    Column("node_id", BigInteger, ForeignKey("nodes.id"), primary_key=True),
    Column("ordinal", Integer, primary_key=True),
    Column("reference_id", Text, nullable=False),
    Column("tags", JSON, nullable=False),
    Column("author", Text, nullable=False),         # who wrote the item (build log #87)
    Column("status", Text, nullable=False, server_default="open"),   # build log #89: open / resolved / withdrawn
    Column("status_note", Text, nullable=True),     # the note item that closed it
    # a GSN element (build log #124); all null / empty for a plain item (a worker's proposal)
    Column("element_id", Text, nullable=True),
    Column("gsn_type", Text, nullable=True),
    Column("element_references", JSON, nullable=False, server_default="[]"),
    Column("under", Text, nullable=True),
)


def _content_values(content: NodeContent) -> dict:
    """The node_content columns of one item besides node, ordinal and reference id."""
    element = content.element
    return dict(tags=sorted(content.tags), author=content.author, status=content.status,
                status_note=content.status_note, element_id=element.element_id if element else None,
                gsn_type=element.gsn_type if element else None,
                element_references=list(element.references) if element else [],
                under=element.under if element else None)


def _content(row) -> NodeContent:
    element = (ElementFields(row.element_id, row.gsn_type, tuple(row.element_references), row.under)
               if row.element_id else None)
    return NodeContent(row.reference_id, frozenset(row.tags), row.author, row.status, row.status_note, element,
                       row.ordinal)


class PostgresTreeStore(TreeStoragePort):
    def __init__(self, conn: Connection):
        self._conn = conn

    def new_id(self):
        return self._conn.execute(text("SELECT nextval(pg_get_serial_sequence('nodes', 'id'))")).scalar_one()

    def get(self, node_id):
        found = self._nodes(select(NODES).where(NODES.c.id == node_id))
        return found[0] if found else None

    def save(self, node):
        row = dict(id=node.id, parent_id=node.parent_id, position=node.position, title=node.title,
                   level_label=node.level_label, state=node.state, labels=sorted(node.labels),
                   context_summary=node.context_summary, last_verified=node.last_verified,
                   depends_on_explicit=node.depends_on is not None, assignee=node.assignee,
                   branch=node.branch, goal_statement=node.goal_statement, preset=node.preset)
        statement = insert(NODES).values(**row)
        self._conn.execute(statement.on_conflict_do_update(
            index_elements=[NODES.c.id], set_={k: statement.excluded[k] for k in row if k != "id"}))
        self._conn.execute(NODE_DEPENDENCIES.delete().where(NODE_DEPENDENCIES.c.node_id == node.id))
        if node.depends_on:
            self._conn.execute(NODE_DEPENDENCIES.insert(), [
                dict(node_id=node.id, depends_on_id=dep, ordinal=i) for i, dep in enumerate(node.depends_on)])

    def children(self, parent_id):
        condition = NODES.c.parent_id.is_(None) if parent_id is None else NODES.c.parent_id == parent_id
        return self._nodes(select(NODES).where(condition).order_by(NODES.c.position, NODES.c.id))

    def subtree(self, root_id):
        tree = select(NODES.c.id).where(NODES.c.id == root_id).cte("tree", recursive=True)
        tree = tree.union_all(select(NODES.c.id).where(NODES.c.parent_id == tree.c.id))
        return self._nodes(select(NODES).where(NODES.c.id.in_(select(tree.c.id))).order_by(NODES.c.id))

    def add_content(self, node_id, content):
        next_ordinal = select(func.coalesce(func.max(NODE_CONTENT.c.ordinal) + 1, 0)).where(
            NODE_CONTENT.c.node_id == node_id).scalar_subquery()
        number = self._conn.execute(NODE_CONTENT.insert().values(
            node_id=node_id, ordinal=next_ordinal, reference_id=content.reference_id,
            **_content_values(content)).returning(NODE_CONTENT.c.ordinal)).scalar_one()
        return dataclasses.replace(content, number=number)

    def replace_content(self, node_id, number, content):
        self._conn.execute(NODE_CONTENT.update().where(
            NODE_CONTENT.c.node_id == node_id, NODE_CONTENT.c.ordinal == number).values(
            reference_id=content.reference_id, **_content_values(content)))

    def content(self, node_id):
        rows = self._conn.execute(select(NODE_CONTENT).where(NODE_CONTENT.c.node_id == node_id)
                                  .order_by(NODE_CONTENT.c.ordinal))
        return [_content(r) for r in rows]

    def _nodes(self, statement) -> list[Node]:
        rows = self._conn.execute(statement).all()
        ids = [r.id for r in rows]
        deps: dict[int, list[int]] = {}
        if ids:
            for d in self._conn.execute(select(NODE_DEPENDENCIES).where(
                    NODE_DEPENDENCIES.c.node_id.in_(ids)).order_by(NODE_DEPENDENCIES.c.ordinal)):
                deps.setdefault(d.node_id, []).append(d.depends_on_id)
        return [Node(id=r.id, parent_id=r.parent_id, position=r.position, title=r.title,
                     level_label=r.level_label, state=r.state, labels=frozenset(r.labels),
                     context_summary=r.context_summary, last_verified=r.last_verified,
                     depends_on=tuple(deps.get(r.id, ())) if r.depends_on_explicit else None,
                     assignee=r.assignee, branch=r.branch, goal_statement=r.goal_statement, preset=r.preset)
                for r in rows]
