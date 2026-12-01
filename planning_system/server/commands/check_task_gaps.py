"""POST /nodes/{id}/gap-check: the gap check before a task starts (roadmap step 12; user: "Yes, add a gap check").
A reviewer judges whether the work can be done from the task's worker brief alone and lists what is missing. One
check per brief version: while the brief is unchanged the latest check is returned (pending, taken, passed, failed
with its gaps, or overridden by the admin); once the planner changes the node, the older checks are superseded and
a new one is opened. `planning task start` refuses a worker until it passes (or the admin overrides it). Who: the
project's planner or admin (whoever may assign the task)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Principal
from planning_system.server.domain.content_review import SUPERSEDED, TARGET_GAP_CHECK

from .command import WriteCommand
from .content_submission import project_of
from .permissions import CanAssign, Permission

WORKER = "worker"


@dataclass(frozen=True)
class GapCheck:
    review_id: str
    node_id: int
    status: str                      # pending | taken | passed | failed | overridden
    gaps: tuple[str, ...]            # failed: what is missing, one line each
    reason: str
    override_note: str = ""


def gap_check_key(project_id: int, node_id: int) -> str:
    return f"{project_id}#gap-N{node_id}"


@dataclass(frozen=True)
class CheckTaskGaps(WriteCommand):
    node_id: int

    def required_permission(self) -> Permission:
        return CanAssign(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        brief = services.briefs.brief(self.node_id, WORKER).text
        version = hashlib.sha256(brief.encode("utf-8")).hexdigest()
        key = gap_check_key(project_of(services, self.node_id), self.node_id)
        current = [r for r in services.reviews.for_item(key)
                   if r.target_kind == TARGET_GAP_CHECK and r.status != SUPERSEDED and r.subject_version == version]
        if current:
            record = current[-1]
        else:
            services.reviews.supersede_for(key)
            record = services.reviews.open_gap_check(project_of(services, self.node_id), self.node_id, key, version)
        return GapCheck(record.id, self.node_id, record.status, tuple(record.findings), record.reason,
                        record.override_note)
