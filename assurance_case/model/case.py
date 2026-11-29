"""AssuranceCase: one immutable case (elements + relationships) and the graph queries over it."""
from __future__ import annotations

from dataclasses import dataclass

from ..errors import UnknownElement
from .types import Element, Relationship, RelationshipType


@dataclass(frozen=True)
class AssuranceCase:
    identifier: str
    subject: str                              # opaque: what the case is about, as its user names it
    elements: tuple[Element, ...] = ()
    relationships: tuple[Relationship, ...] = ()

    def element(self, identifier: str) -> Element:
        for element in self.elements:
            if element.identifier == identifier:
                return element
        raise UnknownElement(f"no element {identifier!r} in case {self.identifier}")

    def has(self, identifier: str) -> bool:
        return any(e.identifier == identifier for e in self.elements)

    def supported_by(self, identifier: str) -> tuple[Element, ...]:
        return self._targets(RelationshipType.SUPPORTED_BY, identifier)

    def in_context_of(self, identifier: str) -> tuple[Element, ...]:
        return self._targets(RelationshipType.IN_CONTEXT_OF, identifier)

    def supports(self, identifier: str) -> tuple[Element, ...]:
        """The elements this one is SupportedBy-linked from (its parents)."""
        return tuple(self.element(r.source) for r in self.relationships
                     if r.relationship_type == RelationshipType.SUPPORTED_BY and r.target == identifier)

    def challenges_to(self, identifier: str) -> tuple[Element, ...]:
        return tuple(self.element(r.source) for r in self.relationships
                     if r.relationship_type == RelationshipType.CHALLENGES and r.target == identifier)

    def support_subtree(self, identifier: str) -> tuple[Element, ...]:
        """Every element reached from this one through SupportedBy, each once, in visiting order."""
        found, stack = {}, list(self.supported_by(identifier))
        while stack:
            element = stack.pop(0)
            if element.identifier not in found:
                found[element.identifier] = element
                stack.extend(self.supported_by(element.identifier))
        return tuple(found.values())

    def _targets(self, kind: RelationshipType, source: str) -> tuple[Element, ...]:
        return tuple(self.element(r.target) for r in self.relationships
                     if r.relationship_type == kind and r.source == source)
