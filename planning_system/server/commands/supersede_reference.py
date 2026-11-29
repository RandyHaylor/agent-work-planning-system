"""POST /references/{reference_id}/supersede {project_id, new_reference_id}: the planner (or admin) marks a newer copy
of a document as superseding the one the project cites. Applied at once (never a candidate, never a confirmation);
then every claim-reviewed item citing the old copy gets a supersede review against the newer one (build log #100).
User quotes are superseded by the all-quotes check instead (supersede_flow)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal

from .command import WriteCommand
from .permissions import CanSupersedeDocument, Permission
from .supersede_flow import check_document_pair, supersede


@dataclass(frozen=True)
class SupersededReference:
    old_reference_id: str
    new_reference_id: str
    review_ids: tuple[str, ...]            # the supersede reviews opened, one per citing item


@dataclass(frozen=True)
class SupersedeReference(WriteCommand):
    project_id: int
    old_reference_id: str
    new_reference_id: str

    def required_permission(self) -> Permission:
        return CanSupersedeDocument(self.project_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        check_document_pair(services, self.project_id, self.old_reference_id, self.new_reference_id)
        opened = supersede(services, self.project_id, self.old_reference_id, self.new_reference_id)
        return SupersededReference(self.old_reference_id, self.new_reference_id, tuple(r.id for r in opened))
