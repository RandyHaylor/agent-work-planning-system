"""GET /nodes/{id}/brief?role=worker|planner: SessionBriefs.brief (build log #71/#72). Same read permission as the
node's context: a worker gets only its own task's brief."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal

from .command import ReadCommand
from .permissions import CanReadNode, Permission


@dataclass(frozen=True)
class GetSessionBrief(ReadCommand):
    node_id: int
    role: str = "worker"
    level_names: tuple = ()          # the planning levels, read from guidance by the route

    def required_permission(self) -> Permission:
        return CanReadNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        return services.briefs.brief(self.node_id, self.role, self.level_names)
