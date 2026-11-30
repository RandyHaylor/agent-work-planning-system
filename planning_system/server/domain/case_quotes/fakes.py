"""Test support: the case citation list in memory."""
from __future__ import annotations

from .citation_list import CaseCitationStoragePort


class InMemoryCaseCitationStore(CaseCitationStoragePort):
    def __init__(self):
        self._rows = {}

    def replace(self, case_id, citations):
        self._rows[case_id] = list(citations)

    def citing(self, reference_id):
        return [r for rows in self._rows.values() for r in rows if r.citation.reference_id == reference_id]

    def for_subjects(self, subjects):
        wanted = set(subjects)
        return [r for rows in self._rows.values() for r in rows if r.subject in wanted]
