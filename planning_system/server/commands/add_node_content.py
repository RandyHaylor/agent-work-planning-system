"""POST /nodes/{id}/content: a planner or admin adds a GSN element (a draft until the node is submitted); a worker
adds a proposal (content_submission). tags are free labels the code never reads."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal

from .command import WriteCommand
from .content_submission import add_item
from .permissions import CanAddContent, Permission


@dataclass(frozen=True)
class AddNodeContent(WriteCommand):
    """type: the GSN element type (planner / admin; none for a worker's proposal). references: the element's quotes,
    each the inline reference JSON or [id:a-b]. under: the element of the same node it hangs under (default: the
    node's Goal)."""
    node_id: int
    text: str
    tags: tuple[str, ...] = ()
    type: Optional[str] = None
    references: Optional[tuple] = None
    under: Optional[str] = None

    def required_permission(self) -> Permission:
        return CanAddContent(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        return add_item(services, self.node_id, principal, self.text, self.tags, self.type, self.references,
                        self.under)
