"""POST /nodes: ProjectTree.create (also insert-before, via position). Refused while a node of the project is in draft
or an earlier review has not passed (review_gate, build log #99, #124). goal_statement: the node's GSN Goal, the full
claim (the title stays brief)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal

from .command import WriteCommand
from .permissions import CanCreateNode, Permission
from .review_gate import require_earlier_reviews_passed


@dataclass(frozen=True)
class CreateNode(WriteCommand):
    parent_id: int
    title: str
    level_label: str
    context_summary: str
    labels: tuple[str, ...] = ()
    depends_on: Optional[tuple[int, ...]] = None
    position: Optional[int] = None
    goal_statement: str = ""

    def required_permission(self) -> Permission:
        return CanCreateNode(self.parent_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        services.enforcement.check_title(self.title)
        require_earlier_reviews_passed(services, self.parent_id, self.labels)
        return services.tree.create(self.parent_id, self.title, self.level_label, self.context_summary,
                                    self.labels, self.depends_on, self.position, self.goal_statement)
