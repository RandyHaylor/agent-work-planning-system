"""GET /nodes/{node_id}/content: the node's current content items, each with its text, tags, author, status and, for
a GSN element, its id, type, references, where it hangs and its review (build log #86 (2), #124). A read view over
existing content and review records, not a new type."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal

from .command import ReadCommand
from .content_submission import project_of
from .permissions import CanReadNode, Permission


@dataclass(frozen=True)
class ContentItemView:
    item: str                          # names the item for replace / resolve / withdraw: element id or number (#139)
    reference_id: str
    text: str
    tags: tuple[str, ...]
    author: Optional[str]
    status: str                        # open / resolved / withdrawn (build log #89)
    status_note: Optional[str]         # the note item that closed it
    element_id: Optional[str]          # None: a worker's proposal
    gsn_type: Optional[str]
    references: tuple[dict, ...]       # the element's inline references
    under: Optional[str]
    review: Optional[dict]             # {status, review_id, reason, draft} of an open element; None otherwise


@dataclass(frozen=True)
class ListNodeContent(ReadCommand):
    node_id: int

    def required_permission(self) -> Permission:
        return CanReadNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        items = services.tree.content(self.node_id)
        argument = services.argument.argument(project_of(services, self.node_id))
        statuses = services.case_verification.statuses(argument)
        return [self._view(services, item, statuses) for item in items]

    @staticmethod
    def _view(services, item, statuses) -> ContentItemView:
        element = item.element
        status = statuses.get(element.element_id) if element is not None else None
        return ContentItemView(
            item.item, item.reference_id, services.references.get(item.reference_id, follow_superseded=False).text,
            tuple(sorted(item.tags)), item.author, item.status, item.status_note,
            element.element_id if element else None, element.gsn_type if element else None,
            tuple(element.references) if element else (), element.under if element else None,
            {"status": status.status, "review_id": status.review_id, "reason": status.reason, "draft": status.draft}
            if status else None)
