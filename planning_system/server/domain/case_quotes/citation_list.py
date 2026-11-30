"""citation_list: the planning side's list of which element cites which quote (build log #120, adapted to node
elements in #124). Each GSN element on a node keeps its references inline; this list is derived from them, one row per
(project, element, reference id, line range), and rewritten in the same transaction whenever the element is written
or closed, so the two never disagree. It answers "which elements cite reference X" without reading every element,
and in Postgres each row's reference id is a foreign key to the references table."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable

from assurance_case import reference_from_dict
from planning_system.server.domain.references import Citation

from .quote_locator import citation_of


@dataclass(frozen=True)
class ElementCitation:
    project_id: int
    node_id: int            # the node the element is on
    element_id: str
    citation: Citation


def element_citations(project_id: int, node_id: int, element_id: str,
                      references: Iterable[dict]) -> list[ElementCitation]:
    """Every quote the element cites inline (its references in their stored JSON form), once each."""
    found = {}
    for data in references:
        found[ElementCitation(project_id, node_id, element_id, citation_of(reference_from_dict(data)))] = None
    return list(found)


class ElementCitationStoragePort(ABC):
    @abstractmethod
    def replace(self, project_id: int, element_id: str, citations: list[ElementCitation]) -> None:
        """The element's whole list becomes exactly these rows (none: the element cites nothing or is closed)."""

    @abstractmethod
    def citing(self, reference_id: str) -> list[ElementCitation]:
        """Every row citing the reference."""

    @abstractmethod
    def for_project(self, project_id: int) -> list[ElementCitation]:
        """Every row of the project, by element id then line range."""
