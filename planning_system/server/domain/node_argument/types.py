"""Types for node_argument: a link a planner adds by hand, and one project's argument as the core sees it plus where
each element lives in the tree."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from assurance_case import AssuranceCase, Element


@dataclass(frozen=True)
class ArgumentLink:
    """A relationship a planner adds by hand (a Strategy over child Goals, a spike's findings, a Challenge)."""
    project_id: int
    relationship: str                # SupportedBy | InContextOf | Challenges (the GSN names)
    source: str                      # element identifier (a node Goal is N<node id>)
    target: str


@dataclass(frozen=True)
class PendingElement:
    """An element about to be written to a node: checked in the argument before anything is stored."""
    node_id: int
    fields: object                   # project_tree.ElementFields
    statement: str
    replaces: Optional[str] = None   # the stored element it takes the place of, when its id changes (#143)


@dataclass(frozen=True)
class ProjectArgument:
    """The project's GSN case, derived from the tree, and the node each element belongs to."""
    project_id: int
    case: AssuranceCase
    element_nodes: dict = field(default_factory=dict)    # element id -> node id
    contents: dict = field(default_factory=dict)         # content element id -> its NodeContent

    def node_of(self, element_id: str) -> int:
        return self.element_nodes[element_id]

    def has(self, element_id: str) -> bool:
        return element_id in self.element_nodes

    def is_node_goal(self, element_id: str) -> bool:
        return element_id not in self.contents

    def parts(self, node_id: int) -> tuple[Element, ...]:
        """The node's Goal, then its open elements in content order."""
        return tuple(e for e in self.case.elements if self.element_nodes.get(e.identifier) == node_id)

    def content_of(self, element_id: str) -> Optional[object]:
        return self.contents.get(element_id)
