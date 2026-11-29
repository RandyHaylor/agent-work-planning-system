"""POST /nodes/{id}/content: CitationEnforcement.check_content (422 naming each bad citation) ->
ProjectTree.add_content -> ReviewLedger.open (planner/admin authors), in one transaction. tags are free labels the
code never reads."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal

from .command import WriteCommand
from .content_submission import content_author, submit
from .permissions import CanAddContent, Permission


@dataclass(frozen=True)
class AddNodeContent(WriteCommand):
    node_id: int
    text: str
    tags: tuple[str, ...] = ()

    def required_permission(self) -> Permission:
        return CanAddContent(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        checked = services.enforcement.check_content(self.text)
        content = services.tree.add_content(self.node_id, self.text, self.tags, content_author(principal))
        return submit(services, self.node_id, content, checked, principal)
