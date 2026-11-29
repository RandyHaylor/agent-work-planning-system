"""content_submission: the steps the content commands share after the citation check passes: open the review
record for the stored item and say "submitted for review", never "approved". Reviews are by author (build log #95):
every item written by a planner or admin is reviewed; a worker's turn-in is not (the planner evaluates it). No label
a writer puts on an item changes that (build log #106)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from planning_system.server.domain.access import ADMIN, PLANNER

from .supersede_flow import open_quote_checks

SUBMITTED_MESSAGE = "submitted for review (not approved)"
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


def content_author(principal) -> str:
    """Who a content item records as its author (build log #86): the agent id, or the role of a plain admin."""
    return principal.agent_id or principal.role


def project_of(services, node_id: int) -> int:
    ancestors = services.tree.ancestors(node_id)
    return ancestors[0].id if ancestors else node_id


def submit(services, node_id: int, content, checked, principal) -> SubmittedContent:
    """checked: the CheckedCitations of the text; principal: the writer. A user quote cited for the first time in
    the project also gets the all-quotes check (supersede spec 2)."""
    open_quote_checks(services, project_of(services, node_id), node_id, content.reference_id, checked.citations)
    if principal.role not in REVIEWED_AUTHOR_ROLES:
        return SubmittedContent(content.reference_id, content.tags, None, TURN_IN_MESSAGE)
    record = services.reviews.open(project_of(services, node_id), node_id, content.reference_id)
    return SubmittedContent(content.reference_id, content.tags, SubmittedReview(record.id, record.status))
