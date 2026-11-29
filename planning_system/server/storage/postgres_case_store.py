"""postgres_case_store: the assurance_case core's CaseStore over table assurance_cases, one schema-validated JSON
document per case in a jsonb column (build log #107)."""
from __future__ import annotations

from sqlalchemy import Column, DateTime, Table, Text, func, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.engine import Connection

from assurance_case import CaseStore, case_from_document, case_to_document

from .metadata import METADATA

ASSURANCE_CASES = Table(
    "assurance_cases", METADATA,
    Column("id", Text, primary_key=True),
    Column("subject", Text, nullable=False, unique=True),
    Column("document", JSONB, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


class PostgresCaseStore(CaseStore):
    def __init__(self, conn: Connection):
        self._conn = conn

    def get(self, case_id):
        return self._one(ASSURANCE_CASES.c.id == case_id)

    def find_by_subject(self, subject):
        return self._one(ASSURANCE_CASES.c.subject == subject)

    def save(self, case):
        document = case_to_document(case)
        statement = insert(ASSURANCE_CASES).values(id=case.identifier, subject=case.subject, document=document)
        self._conn.execute(statement.on_conflict_do_update(
            index_elements=[ASSURANCE_CASES.c.id], set_={"document": document, "updated_at": func.now()}))

    def _one(self, condition):
        row = self._conn.execute(select(ASSURANCE_CASES.c.document).where(condition)).first()
        return case_from_document(row.document) if row else None
