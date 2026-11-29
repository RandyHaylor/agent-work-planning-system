"""CaseEditor: immutable edits of one case. Every method returns a new editor; case() returns the edited case
after the GSN structural checks (IllFormedCase otherwise). Relationships are kept in one canonical order (by source
element, then relationship type, then when linked) so equal cases compare equal however they were built."""
from __future__ import annotations

import dataclasses
from typing import Iterable, Optional

from .errors import IllFormedCase, UnknownElement
from .model import AssuranceCase, Element, ElementType, Reference, Relationship, RelationshipType
from .well_formedness import check_case

_KIND_ORDER = list(RelationshipType)


class CaseEditor:
    def __init__(self, case: AssuranceCase):
        self._case = case

    def add_element(self, identifier: str, element_type: ElementType, statement: str,
                    references: Iterable[Reference] = ()) -> "CaseEditor":
        if self._case.has(identifier):
            raise IllFormedCase(f"identifier {identifier!r} is used twice")
        element = Element(identifier, ElementType(element_type), statement, tuple(references))
        return self._with(elements=self._case.elements + (element,))

    def update_element(self, identifier: str, statement: Optional[str] = None,
                       references: Optional[Iterable[Reference]] = None) -> "CaseEditor":
        """references, when given, replace the element's whole list."""
        changes = {"statement": statement} if statement is not None else {}
        if references is not None:
            changes["references"] = tuple(references)
        return self._replace_element(identifier, **changes)

    def set_undeveloped(self, identifier: str, flag: bool) -> "CaseEditor":
        return self._replace_element(identifier, undeveloped=bool(flag))

    def set_defeated(self, identifier: str, flag: bool) -> "CaseEditor":
        return self._replace_element(identifier, defeated=bool(flag))

    def remove_element(self, identifier: str) -> "CaseEditor":
        self._case.element(identifier)
        return self._with(elements=tuple(e for e in self._case.elements if e.identifier != identifier),
                          relationships=tuple(r for r in self._case.relationships
                                              if identifier not in (r.source, r.target)))

    def link(self, relationship_type: RelationshipType, source: str, target: str) -> "CaseEditor":
        relationship = Relationship(RelationshipType(relationship_type), source, target)
        self._case.element(source), self._case.element(target)
        if relationship in self._case.relationships:
            return self
        return self._with(relationships=self._case.relationships + (relationship,))

    def unlink(self, relationship_type: RelationshipType, source: str, target: str) -> "CaseEditor":
        relationship = Relationship(RelationshipType(relationship_type), source, target)
        if relationship not in self._case.relationships:
            raise UnknownElement(f"no {relationship.relationship_type.value} link {source} -> {target}")
        return self._with(relationships=tuple(r for r in self._case.relationships if r != relationship))

    def case(self) -> AssuranceCase:
        check_case(self._case)
        return self._case

    def _replace_element(self, identifier: str, **changes) -> "CaseEditor":
        old = self._case.element(identifier)
        new = dataclasses.replace(old, **changes)
        return self._with(elements=tuple(new if e is old else e for e in self._case.elements))

    def _with(self, **changes) -> "CaseEditor":
        case = dataclasses.replace(self._case, **changes)
        return CaseEditor(dataclasses.replace(case, relationships=_canonical(case)))


def _canonical(case: AssuranceCase) -> tuple[Relationship, ...]:
    position = {e.identifier: i for i, e in enumerate(case.elements)}
    linked = {r: i for i, r in enumerate(case.relationships)}
    return tuple(sorted(case.relationships, key=lambda r: (position.get(r.source, len(position)),
                                                           _KIND_ORDER.index(r.relationship_type), linked[r])))
