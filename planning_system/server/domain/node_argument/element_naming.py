"""element_naming: GSN element identifiers and names as callers write them. A node's Goal is N<node id>; a content
element gets the next free GSN-style id in the project (G1, S1, Sn1, C1, A1, J1)."""
from __future__ import annotations

import re
from typing import Iterable

from assurance_case import ElementType, RelationshipType
from planning_system.errors import Invalid

PREFIXES = {ElementType.GOAL: "G", ElementType.STRATEGY: "S", ElementType.SOLUTION: "Sn",
            ElementType.CONTEXT: "C", ElementType.ASSUMPTION: "A", ElementType.JUSTIFICATION: "J"}
_RELATIONSHIPS = {"supportedby": RelationshipType.SUPPORTED_BY, "supported_by": RelationshipType.SUPPORTED_BY,
                  "incontextof": RelationshipType.IN_CONTEXT_OF, "in_context_of": RelationshipType.IN_CONTEXT_OF,
                  "challenges": RelationshipType.CHALLENGES}
# what an element hangs under its parent by: claims and evidence support it, the rest is its context
SUPPORTING = frozenset({ElementType.GOAL, ElementType.STRATEGY, ElementType.SOLUTION})


def node_goal_id(node_id: int) -> str:
    return f"N{node_id}"


def element_type(name: str) -> ElementType:
    for candidate in ElementType:
        if candidate.value.lower() == (name or "").strip().lower():
            return candidate
    raise Invalid(f"unknown GSN element type {name!r}: one of {', '.join(t.value for t in ElementType)}")


def id_prefix(gsn_type: str) -> str:
    """The id prefix of a GSN type: G, S, Sn, C, A, J."""
    return PREFIXES[element_type(gsn_type)]


def relationship_type(name: str) -> RelationshipType:
    found = _RELATIONSHIPS.get((name or "").strip().lower())
    if found is None:
        raise Invalid(f"unknown GSN relationship {name!r}: SupportedBy, InContextOf or Challenges")
    return found


def hanging_relationship(kind: ElementType) -> RelationshipType:
    return RelationshipType.SUPPORTED_BY if kind in SUPPORTING else RelationshipType.IN_CONTEXT_OF


def next_element_id(kind: ElementType, taken: Iterable[str]) -> str:
    prefix = PREFIXES[kind]
    pattern = re.compile(rf"{re.escape(prefix)}(\d+)")
    numbers = [int(m.group(1)) for t in taken if (m := pattern.fullmatch(t))]
    return f"{prefix}{max(numbers, default=0) + 1}"
