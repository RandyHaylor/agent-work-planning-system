"""POST /nodes/{id}/supplementary: ProjectTree.insert_before(node_id, title, labels={kind label},
context_summary, goal_statement). kind: tech_spike | requirement_request. Refused while a node of the project is in
draft or an earlier review has not passed (review_gate, build log #99, #124).
challenges: an escalation that disputes an element records a GSN Challenge from the new node's Goal to it (user
2026-11-29: "Only disputes are Challenges"); a question or a request for clarification gives none."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from assurance_case import RelationshipType
from planning_system.contract import Invalid, NotFound, Principal
from planning_system.server.domain.node_argument import node_goal_id
from planning_system.server.domain.project_tree import REQUIREMENT_REQUEST, TECH_SPIKE

from .command import WriteCommand
from .content_submission import project_of
from .permissions import CanCreateSupplementaryTask, Permission
from .review_gate import require_earlier_reviews_passed

KIND_LABELS = {"tech_spike": TECH_SPIKE, "requirement_request": REQUIREMENT_REQUEST}
SUPPLEMENTARY_KINDS = frozenset(KIND_LABELS)


@dataclass(frozen=True)
class CreateSupplementaryTask(WriteCommand):
    node_id: int
    kind: str
    title: str
    context_summary: str
    goal_statement: str = ""
    challenges: Optional[str] = None           # the element this escalation disputes

    def __post_init__(self) -> None:
        if self.kind not in SUPPLEMENTARY_KINDS:
            raise Invalid(f"kind must be one of {sorted(SUPPLEMENTARY_KINDS)}")

    def required_permission(self) -> Permission:
        return CanCreateSupplementaryTask(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        services.enforcement.check_title(self.title)
        require_earlier_reviews_passed(services, self.node_id, (KIND_LABELS[self.kind],))
        project_id = project_of(services, self.node_id)
        if self.challenges and not services.argument.argument(project_id).has(self.challenges):
            raise NotFound(f"no element {self.challenges!r} in project {project_id}'s argument to challenge")
        node = services.tree.insert_before(self.node_id, self.title, (KIND_LABELS[self.kind],),
                                           self.context_summary, self.goal_statement)
        if self.challenges:
            services.argument.link(project_id, RelationshipType.CHALLENGES.value, node_goal_id(node.id),
                                   self.challenges)
        return node
