"""override_rule (private): what an admin override does to a record (roadmap step 4, build log #142). Shared by the
ledger and its fake so both apply the same rule."""
from __future__ import annotations

import dataclasses
from datetime import datetime

from planning_system.errors import Conflict, Invalid

from .types import FAILED, GATING_KINDS, OVERRIDDEN, ReviewRecord


def overridden(record: ReviewRecord, note: str, now: datetime) -> ReviewRecord:
    """The record overridden with the note: status overridden, verdict and reason kept. Only a failed review of a
    gating kind (agent interpretation); the note must say something."""
    if record.status != FAILED or record.target_kind not in GATING_KINDS:
        raise Conflict(f"review {record.id} is {record.status} ({record.target_kind}); only a failed element or "
                       "supersede review can be overridden")
    if not note.strip():
        raise Invalid("an override needs a note saying why (--note)")
    return dataclasses.replace(record, status=OVERRIDDEN, override_note=note.strip(), overridden_at=now)
