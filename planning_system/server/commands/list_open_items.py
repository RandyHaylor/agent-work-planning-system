"""GET /projects/{project_id}/open-items: the project's open items, a view over existing content (build log #61):
every line of an open content item that starts RESEARCH:, ASK USER: or VERIFY WITH USER:. Not a type and not a label:
the view finds the lines by what they say; a planner's open item is still reviewed like any of its items (a question
makes no claim)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal
from planning_system.server.domain.project_tree import CONTENT_OPEN

from .command import ReadCommand
from .permissions import CanReadNode, Permission

OPEN_ITEM_PREFIXES = ("RESEARCH:", "ASK USER:", "VERIFY WITH USER:")


@dataclass(frozen=True)
class OpenItems:
    node_id: int
    node_title: str
    reference_id: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class ListOpenItems(ReadCommand):
    project_id: int

    def required_permission(self) -> Permission:
        return CanReadNode(self.project_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        found = []
        for node in services.tree.list_nodes(self.project_id):
            for item in services.tree.content(node.id):
                if item.status != CONTENT_OPEN:          # resolved/withdrawn: build log #89
                    continue
                lines = open_item_lines(services.references.get(item.reference_id, follow_superseded=False).text)
                if lines:
                    found.append(OpenItems(node.id, node.title, item.reference_id, lines))
        return found


def open_item_lines(text: str) -> tuple[str, ...]:
    stripped = (line.strip() for line in text.splitlines())
    return tuple(line for line in stripped if line.startswith(OPEN_ITEM_PREFIXES))
