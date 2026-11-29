"""GSN element and relationship types (GSN Community Standard v3, SCSC Assurance Case Working Group,
CC BY 4.0, https://scsc.uk/gsn). Values are the GSN names.

A Reference points at a part of some resource, in the shape of a W3C Web Annotation SpecificResource
(https://www.w3.org/TR/annotation-model/#specific-resources): `source` is the resource's IRI and `selector` an optional
value-based selector (e.g. a FragmentSelector, https://www.w3.org/TR/annotation-model/#fragment-selector). The core
stores and shows references; it never reads what they point at (see assurance_case.references)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class ElementType(str, Enum):
    GOAL = "Goal"
    STRATEGY = "Strategy"
    SOLUTION = "Solution"
    CONTEXT = "Context"
    ASSUMPTION = "Assumption"
    JUSTIFICATION = "Justification"


class RelationshipType(str, Enum):
    SUPPORTED_BY = "SupportedBy"
    IN_CONTEXT_OF = "InContextOf"
    CHALLENGES = "Challenges"        # dialectic extension


@dataclass(frozen=True)
class Selector:
    """Which part of the source is meant: a Web Annotation selector given by one value (FragmentSelector,
    CssSelector, XPathSelector). conforms_to names the value's syntax (e.g. RFC 5147 for lines of plain text)."""
    type: str
    value: str
    conforms_to: Optional[str] = None


@dataclass(frozen=True)
class Reference:
    source: str                          # IRI of the referenced resource; opaque to the core
    selector: Optional[Selector] = None

    def locator(self) -> str:
        """The reference as one string: the source IRI, with the selector's value as its fragment."""
        return self.source + (f"#{self.selector.value}" if self.selector else "")


@dataclass(frozen=True)
class Element:
    identifier: str                      # mandatory in GSN v3
    element_type: ElementType
    statement: str
    references: tuple[Reference, ...] = ()   # what the element cites; a Solution's are its evidence items
    undeveloped: bool = False            # Goal / Strategy whose argument is not yet developed
    defeated: bool = False               # dialectic: the element is defeated


@dataclass(frozen=True)
class Relationship:
    relationship_type: RelationshipType
    source: str
    target: str
