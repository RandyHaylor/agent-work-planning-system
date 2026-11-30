"""Test support: the element citation list in memory."""
from __future__ import annotations

from .citation_list import ElementCitationStoragePort


class InMemoryElementCitationStore(ElementCitationStoragePort):
    def __init__(self):
        self._rows = {}

    def replace(self, project_id, element_id, citations):
        self._rows[(project_id, element_id)] = list(citations)

    def citing(self, reference_id):
        return [r for rows in self._rows.values() for r in rows if r.citation.reference_id == reference_id]

    def for_project(self, project_id):
        rows = [r for (project, _), rows in self._rows.items() if project == project_id for r in rows]
        return sorted(rows, key=lambda r: (r.element_id, r.citation.reference_id, r.citation.start_line,
                                           r.citation.end_line))
