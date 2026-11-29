"""CaseStore: where cases are kept (port), and InMemoryCaseStore. A system using the core supplies its own store
(e.g. a database table holding each case's document)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from .document import case_from_document, case_to_document
from .model import AssuranceCase


class CaseStore(ABC):
    @abstractmethod
    def get(self, case_id: str) -> Optional[AssuranceCase]: ...

    @abstractmethod
    def find_by_subject(self, subject: str) -> Optional[AssuranceCase]: ...

    @abstractmethod
    def save(self, case: AssuranceCase) -> None:
        """Insert or replace the case with the same identifier."""


class InMemoryCaseStore(CaseStore):
    """Keeps each case as its document, so it exercises the same codec as any real store."""

    def __init__(self):
        self._documents: dict[str, dict] = {}

    def get(self, case_id):
        document = self._documents.get(case_id)
        return case_from_document(document) if document else None

    def find_by_subject(self, subject):
        return next((case_from_document(d) for d in self._documents.values() if d["subject"] == subject), None)

    def save(self, case):
        self._documents[case.identifier] = case_to_document(case)
