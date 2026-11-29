"""PUT /nodes/{id}/content/{reference_id}: only the item's author (or admin, for repair) -> gate ->
ProjectTree.replace_content -> the old item's reviews superseded -> a new review opened. tags None keeps the old
item's tags (they carry its claim tag). Build log #86: agent reports are never overwritten by another agent; a
planner adds its own note instead."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Forbidden, NotFound, Principal
from planning_system.server.domain.access import ADMIN

from .command import WriteCommand
from .content_submission import content_author, submit
from .permissions import CanAddContent, Permission


@dataclass(frozen=True)
class ReplaceNodeContent(WriteCommand):
    node_id: int
    reference_id: str
    text: str
    tags: Optional[tuple[str, ...]] = None

    def required_permission(self) -> Permission:
        return CanAddContent(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        old = self._old_item(services)
        self._require_author(old, principal)
        tags = self.tags if self.tags is not None else tuple(sorted(old.tags))
        claim = services.enforcement.check_content(self.text, tags)
        content = services.tree.replace_content(self.node_id, self.reference_id, self.text, tags)
        services.reviews.supersede_for(self.reference_id)
        return submit(services, self.node_id, content, claim, principal)

    def _old_item(self, services):
        old = next((c for c in services.tree.content(self.node_id) if c.reference_id == self.reference_id), None)
        if old is None:
            raise NotFound(f"content {self.reference_id} on node {self.node_id}")
        return old

    @staticmethod
    def _require_author(old, principal: Principal) -> None:
        if principal.role == ADMIN or old.author == content_author(principal):
            return
        writer = old.author or "another agent (before authors were recorded)"
        raise Forbidden(f"content {old.reference_id} was written by {writer}; only its author may replace it: "
                        "add your own note instead (`planning content add`)")
