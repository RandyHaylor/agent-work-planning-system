"""POST /nodes/{id}/content/{reference_id}/status: close an open content item as resolved or withdrawn (build log
#89). The note saying why is required and is stored as the caller's own content item through the same gate as any
content (claim tags, citations, review), so a resolve citing the user's answer is tagged decision / requirement.
The status is a property of the item, not a new type; open-items skips closed items and their reviews don't gate new nodes.
Who: the item's author, a planner, or admin."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Forbidden, Invalid, NotFound, Principal
from planning_system.server.domain.access import ADMIN, PLANNER
from planning_system.server.domain.project_tree import CLOSED_CONTENT_STATUSES, CONTENT_OPEN

from .command import WriteCommand
from .content_submission import SubmittedContent, content_author, submit
from .permissions import CanAddContent, Permission


@dataclass(frozen=True)
class ClosedContent:
    item: Any                        # the closed NodeContent (status, status_note)
    note: SubmittedContent           # the note item, submitted for review like any content


@dataclass(frozen=True)
class SetContentStatus(WriteCommand):
    node_id: int
    reference_id: str
    status: str
    note: str
    tags: tuple[str, ...] = ("note",)

    def __post_init__(self):
        if self.status not in CLOSED_CONTENT_STATUSES:
            raise Invalid(f"status must be one of {sorted(CLOSED_CONTENT_STATUSES)}, not {self.status!r}")
        if not self.note.strip():
            raise Invalid("a note saying why is required (--note \"... [ref:start-end]\")")

    def required_permission(self) -> Permission:
        return CanAddContent(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        item = self._open_item(services)
        if principal.role not in (ADMIN, PLANNER) and item.author != content_author(principal):
            raise Forbidden(f"content {item.reference_id} was written by {item.author}; only "
                            f"its author or a planner may mark it {self.status}: add your own note instead")
        claim = services.enforcement.check_content(self.note, self.tags)
        note = services.tree.add_content(self.node_id, self.note, self.tags, content_author(principal))
        closed = services.tree.set_content_status(self.node_id, self.reference_id, self.status, note.reference_id)
        return ClosedContent(closed, submit(services, self.node_id, note, claim, principal))

    def _open_item(self, services):
        item = next((c for c in services.tree.content(self.node_id) if c.reference_id == self.reference_id), None)
        if item is None:
            raise NotFound(f"content {self.reference_id} on node {self.node_id}")
        if item.status != CONTENT_OPEN:
            raise Invalid(f"content {self.reference_id} is already {item.status}")
        return item
