"""citation_list: the planning side's list of which case elements cite which quote (build log #120). The case JSON
keeps each element's references inline (the core is unchanged); this list is derived from them, one row per
(case, element, reference id, line range), and rewritten in the same transaction on every case save, so the two
never disagree. It answers "which elements cite reference X" without scanning case documents, and in Postgres
each row's reference id is a foreign key to the references table."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable

from assurance_case import AssuranceCase, CaseStore
from planning_system.server.domain.references import Citation

from .quote_locator import citation_of


@dataclass(frozen=True)
class ElementCitation:
    case_id: str
    subject: str            # the case's subject (node:<id>), copied from the case
    element_id: str
    citation: Citation


def element_citations(case: AssuranceCase) -> list[ElementCitation]:
    """Every quote the case's elements cite inline, once per element and quote."""
    found = {}
    for element in case.elements:
        for reference in element.references:
            row = ElementCitation(case.identifier, case.subject, element.identifier, citation_of(reference))
            found[row] = None
    return list(found)


class CaseCitationStoragePort(ABC):
    @abstractmethod
    def replace(self, case_id: str, citations: list[ElementCitation]) -> None:
        """The case's whole list becomes exactly these rows."""

    @abstractmethod
    def citing(self, reference_id: str) -> list[ElementCitation]:
        """Every row citing the reference."""

    @abstractmethod
    def for_subjects(self, subjects: Iterable[str]) -> list[ElementCitation]:
        """Every row of the cases filed under these subjects."""


class CitationListedCaseStore(CaseStore):
    """The core's CaseStore with the citation list kept beside it: every save rewrites the case's rows."""

    def __init__(self, cases: CaseStore, citations: CaseCitationStoragePort):
        self._cases, self._citations = cases, citations

    def get(self, case_id):
        return self._cases.get(case_id)

    def find_by_subject(self, subject):
        return self._cases.find_by_subject(subject)

    def save(self, case):
        self._cases.save(case)
        self._citations.replace(case.identifier, element_citations(case))
