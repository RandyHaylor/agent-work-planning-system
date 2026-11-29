"""content_submission: the steps the two content commands share after the gate passes: open the review
record for the stored item and say "submitted for review", never "approved" (spec "Flow" 2-3). A claim the
gate marks as not reviewed (open_items, build log #61) is stored with no review record. Reviews are by author
(build log #95): only items written by a planner or admin are claim-reviewed; a worker's turn-in is not (the
planner evaluates it)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from planning_system.server.domain.access import ADMIN, PLANNER

from .supersede_flow import open_quote_checks

SUBMITTED_MESSAGE = "submitted for review (not approved)"
NOT_REVIEWED_MESSAGE = "stored; open items are not reviewed (list them with `planning open-items`)"
TURN_IN_MESSAGE = "stored; worker turn-ins are not claim-reviewed (the planner evaluates them)"
REVIEWED_AUTHOR_ROLES = (PLANNER, ADMIN)


@dataclass(frozen=True)
class SubmittedReview:
    id: str
    status: str


@dataclass(frozen=True)
class SubmittedContent:
    reference_id: str
    tags: frozenset
    review: Optional[SubmittedReview]
    message: str = SUBMITTED_MESSAGE
    node_review: Optional[SubmittedReview] = None     # the whole-node guess screen this change opened


def content_author(principal) -> str:
    """Who a content item records as its author (build log #86): the agent id, or the role of a plain admin."""
    return principal.agent_id or principal.role


def project_of(services, node_id: int) -> int:
    ancestors = services.tree.ancestors(node_id)
    return ancestors[0].id if ancestors else node_id


def open_node_review(services, node_id: int) -> SubmittedReview:
    """The node changed (content, title or summary): one whole-node guess screen (build log #60 (5))."""
    record = services.reviews.open_node(project_of(services, node_id), node_id)
    return SubmittedReview(record.id, record.status)


def submit(services, node_id: int, content, claim, principal) -> SubmittedContent:
    """claim: the gate's CheckedClaim; principal: the writer. A user quote cited for the first time in the project
    also gets the all-quotes check (supersede spec 2)."""
    open_quote_checks(services, project_of(services, node_id), node_id, content.reference_id, claim.citations)
    if claim.reviewed and principal.role not in REVIEWED_AUTHOR_ROLES:
        return SubmittedContent(content.reference_id, content.tags, None, TURN_IN_MESSAGE,
                                open_node_review(services, node_id))
    if not claim.reviewed:
        return SubmittedContent(content.reference_id, content.tags, None, NOT_REVIEWED_MESSAGE,
                                open_node_review(services, node_id))
    record = services.reviews.open(project_of(services, node_id), node_id, content.reference_id, claim.claim_tag)
    return SubmittedContent(content.reference_id, content.tags, SubmittedReview(record.id, record.status),
                            node_review=open_node_review(services, node_id))
