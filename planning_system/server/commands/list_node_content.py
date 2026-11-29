"""GET /nodes/{node_id}/content: the node's current content items, each with its text, tags, author and the
latest review of that item (build log #86 (2): agents kept trying to read their node back). A read view over
existing content and review records, not a new type."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal
from planning_system.server.domain.content_review import TARGET_CONTENT

from .command import ReadCommand
from .content_submission import project_of
from .permissions import CanReadNode, Permission


@dataclass(frozen=True)
class ItemReview:
    id: str
    status: str
    reason: str


@dataclass(frozen=True)
class ContentItemView:
    reference_id: str
    text: str
    tags: tuple[str, ...]
    author: Optional[str]
    status: str                        # open / resolved / withdrawn (build log #89)
    status_note: Optional[str]         # the note item that closed it
    review: Optional[ItemReview]       # the item's latest review; None when it has none (e.g. open_items)


@dataclass(frozen=True)
class ListNodeContent(ReadCommand):
    node_id: int

    def required_permission(self) -> Permission:
        return CanReadNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        items = services.tree.content(self.node_id)
        latest = self._latest_reviews(services)
        return [ContentItemView(item.reference_id,
                                services.references.get(item.reference_id, follow_superseded=False).text,
                                tuple(sorted(item.tags)), item.author, item.status, item.status_note,
                                latest.get(item.reference_id))
                for item in items]

    def _latest_reviews(self, services) -> dict[str, ItemReview]:
        """content reference id -> its newest content review (the ledger lists oldest first)."""
        latest = {}
        for record in services.reviews.list(project_of(services, self.node_id), node_id=self.node_id):
            if record.content_reference_id and record.target_kind == TARGET_CONTENT:
                latest[record.content_reference_id] = ItemReview(record.id, record.status, record.reason)
        return latest
