"""decisions_without_reviewer (private): the two ways a record is decided without a reviewer, shared by the ledger and
its fake so both apply the same rules:
- override: the admin overrides a failed review (roadmap step 4, build log #142);
- skip: the evidence check is switched off in config for that element (roadmap step 6, build log #144)."""
from __future__ import annotations

import dataclasses
from datetime import datetime

from planning_system.errors import Conflict, Invalid

from .types import FAILED, OVERRIDABLE_KINDS, OVERRIDDEN, PENDING, SKIPPED, ReviewRecord


def overridden(record: ReviewRecord, note: str, now: datetime) -> ReviewRecord:
    """The record overridden with the note: status overridden, verdict and reason kept. Only a failed element,
    supersede or gap check review (agent interpretation; the gap check: roadmap step 12); the note must say
    something."""
    if record.status != FAILED or record.target_kind not in OVERRIDABLE_KINDS:
        raise Conflict(f"review {record.id} is {record.status} ({record.target_kind}); only a failed element, "
                       "supersede or gap check review can be overridden")
    if not note.strip():
        raise Invalid("an override needs a note saying why (--note)")
    return dataclasses.replace(record, status=OVERRIDDEN, override_note=note.strip(), overridden_at=now)


def skipped(record: ReviewRecord, reason: str, now: datetime) -> ReviewRecord:
    """A pending record decided as skipped (its check is off in config): verdict skipped, the reason kept."""
    if record.status != PENDING:
        raise Conflict(f"review {record.id} is {record.status}; only a pending review can be skipped")
    return dataclasses.replace(record, status=SKIPPED, verdict=SKIPPED, reason=reason, decided_at=now)
