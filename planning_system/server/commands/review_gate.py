"""review_gate: no new node in a project until every node there has been submitted and every earlier review has
passed (build log #99, #124).
User 2026-11-28: "Other nodes can't be added until all previously added nodes pass review. You can't build a pyramid
of lies!!!!" User 2026-11-29 ("Draft, then submit"): "A node still in draft blocks new nodes the same way a failed
review does."

Used by the commands that add a node (create, insert-before via position, supplementary tasks). Content can still be
added to existing nodes: that is how a failed review gets fixed. Not gated: a standing review task (label "review"),
since reviewing is what clears the gate."""
from __future__ import annotations

from planning_system.contract import Conflict
from planning_system.server.domain.access import REVIEW_TASK_LABEL

from .content_submission import project_of

FIX_HINT = ("Submit each draft node (`planning nodes submit NODE`) and wait for its reviews (`planning review list`). "
            "A failed review means the claim and its references don't line up: make them line up (replace your "
            "element: add, swap or remove references or Solutions, ask the user for a quote, and/or update the "
            "wording; fix a wrong GSN type), or withdraw the element; then submit the node again.")


def require_earlier_reviews_passed(services, node_id: int, labels) -> None:
    """node_id: the node the new one goes under or before. Conflict (409) naming each draft node and open review."""
    if REVIEW_TASK_LABEL in labels:
        return
    project_id = project_of(services, node_id)
    drafts = services.case_verification.draft_nodes(project_id)
    blocking = services.reviews.blocking_in_project(project_id)
    if not drafts and not blocking:
        return
    listed = [f"node {n} is in draft" for n in drafts]
    listed += [f"{r.id} ({r.status} {r.target_kind}, node {r.node_id}, element {r.content_reference_id}"
               + (f": {r.reason}" if r.reason else "") + ")" for r in blocking]
    raise Conflict(f"no new node until every node is submitted and every earlier review passes: "
                   f"{'; '.join(listed)}. {FIX_HINT}")
