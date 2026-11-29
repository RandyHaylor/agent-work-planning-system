"""review_gate: no new node in a project until every earlier planning item there has passed review (build log #99).
User 2026-11-28: "When a node is written, it is then immediately reviewed. Other nodes can't be added until all
previously added nodes pass review. You can't build a pyramid of lies!!!!"

Used by the commands that add a node (create, insert-before via position, supplementary tasks). Content can still be
added to existing nodes: that is how a failed review gets fixed. Not gated: a standing review task (label "review"),
since reviewing is what clears the gate; reviews of a resolved or withdrawn item (build log #89)."""
from __future__ import annotations

from planning_system.contract import Conflict
from planning_system.server.domain.access import REVIEW_TASK_LABEL
from planning_system.server.domain.content_review import TARGET_CASE_ELEMENT
from planning_system.server.domain.project_tree import CLOSED_CONTENT_STATUSES

from .content_submission import project_of

FIX_HINT = ("Wait for pending reviews (`planning review list`). A failed review means the claim and its references "
            "don't line up: make them line up (replace your own item or update the case element: add, swap or remove "
            "references or Solutions, ask the user for a quote, and/or update the wording; fix a wrong GSN type), or "
            "withdraw the item / remove the element; then add the node.")


def require_earlier_reviews_passed(services, node_id: int, labels) -> None:
    """node_id: the node the new one goes under or before. Conflict (409) naming each open review."""
    if REVIEW_TASK_LABEL in labels:
        return
    blocking = [r for r in services.reviews.blocking_in_project(project_of(services, node_id))
                if not _closed(services, r)]
    if blocking:
        listed = "; ".join(f"{r.id} ({r.status}, node {r.node_id}, {_item_label(r)}"
                           + (f": {r.reason}" if r.reason else "") + ")" for r in blocking)
        raise Conflict(f"no new node until every earlier planning item passes review: {listed}. {FIX_HINT}")


def _item_label(record) -> str:
    if record.target_kind == TARGET_CASE_ELEMENT:
        return f"case element {record.content_reference_id}"
    return f"content {record.content_reference_id}"


def _closed(services, record) -> bool:
    item = next((c for c in services.tree.content(record.node_id) if c.reference_id == record.content_reference_id),
                None)
    return item is not None and item.status in CLOSED_CONTENT_STATUSES
