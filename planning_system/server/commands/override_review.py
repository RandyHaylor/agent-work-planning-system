"""POST /reviews/{id}/override {note}: the admin overrides a failed review (roadmap step 4, build log #142; user:
"Always on + admin override"). Admin only. The review stops gating; its verdict, reason and the note stay in the
element's review history."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal

from .command import WriteCommand
from .permissions import Permission, RoleIs


@dataclass(frozen=True)
class OverrideReview(WriteCommand):
    review_id: str
    note: str

    def required_permission(self) -> Permission:
        return RoleIs(("admin",))

    def run(self, services, principal: Optional[Principal]) -> Any:
        return services.reviews.override(self.review_id, self.note)
