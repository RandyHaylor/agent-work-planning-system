"""POST /nodes: ProjectTree.create (also insert-before, via position). Refused while an earlier planning item in
the project has not passed review (review_gate, build log #99)."""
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

    def required_permission(self) -> Permission:
        return CanCreateNode(self.parent_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        services.enforcement.check_title(self.title)
        require_earlier_reviews_passed(services, self.parent_id, self.labels)
        return services.tree.create(self.parent_id, self.title, self.level_label, self.context_summary,
                                    self.labels, self.depends_on, self.position)
