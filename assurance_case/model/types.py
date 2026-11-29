"""GSN element and relationship types (GSN Community Standard v3, SCSC Assurance Case Working Group,
CC BY 4.0, https://scsc.uk/gsn). Values are the GSN names."""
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
class Element:
    identifier: str                  # mandatory in GSN v3
    element_type: ElementType
    statement: str
    reference: Optional[str] = None  # Solution only: an opaque reference to an evidence item, never resolved here
    undeveloped: bool = False        # Goal / Strategy whose argument is not yet developed
    defeated: bool = False           # dialectic: the element is defeated


@dataclass(frozen=True)
class Relationship:
    relationship_type: RelationshipType
    source: str
    target: str
