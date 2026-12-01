"""POST /nodes/{id}/content/{item}/status: close one open content item, named as in replace_node_content (an element
id or a proposal's number, never a shared reference id: build log #139), as resolved or withdrawn (build log
#89). The note saying why is required and is stored as the caller's own item through the same steps as any content: a
GSN element (a draft, with its type) from a planner or admin, a proposal from a worker. The status is a property of
the item, not a new type. A closed element leaves the argument: its citation rows go and its reviews are superseded,
so they no longer hold back new nodes. Who: the item's author, a planner, or admin."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Forbidden, Invalid, NotFound, Principal
from planning_system.server.domain.access import ADMIN, PLANNER
from planning_system.server.domain.project_tree import CLOSED_CONTENT_STATUSES, CONTENT_OPEN, find_item

from .command import WriteCommand
from .content_submission import StoredContent, add_item, content_author, project_of, require_well_formed
from .permissions import CanAddContent, Permission


@dataclass(frozen=True)
class ClosedContent:
    item: Any                        # the closed NodeContent (status, status_note)
    note: StoredContent              # the note item


@dataclass(frozen=True)
class SetContentStatus(WriteCommand):
    node_id: int
    item: str
    status: str
    note: str
    tags: tuple[str, ...] = ()
    type: Optional[str] = None                 # the note's GSN type (planner / admin)
    references: Optional[tuple] = None         # the note's quotes (planner / admin)

    def __post_init__(self):
        if self.status not in CLOSED_CONTENT_STATUSES:
            raise Invalid(f"status must be one of {sorted(CLOSED_CONTENT_STATUSES)}, not {self.status!r}")
        if not self.note.strip():
            raise Invalid("a note saying why is required (--note \"...\")")

    def required_permission(self) -> Permission:
        return CanAddContent(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        item = self._open_item(services)
        if principal.role not in (ADMIN, PLANNER) and item.author != content_author(principal):
            raise Forbidden(f"content {item.item} was written by {item.author}; only "
                            f"its author or a planner may mark it {self.status}: add your own note instead")
        note = add_item(services, self.node_id, principal, self.note, self.tags, self.type, self.references)
        closed = services.tree.set_content_status(self.node_id, self.item, self.status, note.reference_id)
        if closed.element is not None:
            services.case_verification.forget(project_of(services, self.node_id), closed.element.element_id)
        require_well_formed(services, self.node_id)
        return ClosedContent(closed, note)

    def _open_item(self, services):
        item = find_item(services.tree.content(self.node_id), self.item)
        if item is None:
            raise NotFound(f"no item {self.item!r} on node {self.node_id}: name an element by its id (G1, Sn2) or a "
                           "proposal by its number (`item` in `planning content list`)")
        if item.status != CONTENT_OPEN:
            raise Invalid(f"content {self.item} is already {item.status}")
        return item
