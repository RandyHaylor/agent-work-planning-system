"""ReviewLedgerService: the real ledger over ReviewStoragePort. take_next expires old leases, then takes
the oldest pending record row-locked (SKIP LOCKED in Postgres) inside the caller's transaction (the
CommandRunner owns it, build log #13)."""
from __future__ import annotations

import dataclasses
import uuid
from datetime import timedelta
from typing import Callable, Optional

from planning_system.errors import Conflict, NotFound

from .interface import ReviewLedger
from .decisions_without_reviewer import overridden, skipped
from .ports import Clock, ReviewStoragePort
from .review_packet_builder import ReviewPacketBuilder
from .types import (BLOCKING_STATUSES, DEFAULT_LEASE, PENDING, STATUSES, SUPERSEDED, TAKEN, GATING_KINDS,
                    TARGET_ELEMENT, TARGET_GAP_CHECK, TARGET_QUOTE_CHECK, TARGET_SUPERSEDE, ReviewRecord,
                    decided_status)


class ReviewLedgerService(ReviewLedger):
    def __init__(self, storage: ReviewStoragePort, references, tree, clock: Clock,
                 subjects: Callable, project_citations: Callable, lease: timedelta = DEFAULT_LEASE,
                 task_briefs: Optional[Callable[[int], str]] = None):
        """subjects: record -> ReviewSubject (what an element / supersede review is about; the verification
        wrapper's); project_citations: project id -> every citation in the project; task_briefs: node id -> the
        worker brief a gap check judges."""
        self._storage, self._clock, self._lease = storage, clock, lease
        self._packets = ReviewPacketBuilder(references, tree, subjects, project_citations, task_briefs)

    def open_element(self, project_id, node_id, element_key, subject_version, judged):
        return self._add(project_id, node_id, element_key, target_kind=TARGET_ELEMENT,
                         subject_version=subject_version, **_judged(judged))

    def for_item(self, content_reference_id):
        return self._storage.find(content_reference_id=content_reference_id)

    def open_supersede(self, project_id, node_id, content_reference_id, replaces_reference_id,
                       against_reference_id, judged):
        return self._add(project_id, node_id, content_reference_id, target_kind=TARGET_SUPERSEDE,
                         replaces_reference_id=replaces_reference_id, against_reference_id=against_reference_id,
                         **_judged(judged))

    def open_quote_check(self, project_id, node_id, content_reference_id, new_quote_reference_id):
        return self._add(project_id, node_id, content_reference_id, target_kind=TARGET_QUOTE_CHECK,
                         against_reference_id=new_quote_reference_id)

    def open_gap_check(self, project_id, node_id, content_reference_id, subject_version):
        return self._add(project_id, node_id, content_reference_id, target_kind=TARGET_GAP_CHECK,
                         subject_version=subject_version)

    def _add(self, project_id, node_id, content_reference_id, **kind) -> ReviewRecord:
        record = ReviewRecord(id=f"rev-{uuid.uuid4()}", project_id=project_id, node_id=node_id,
                              content_reference_id=content_reference_id, status=PENDING,
                              reviewer=None, taken_at=None, reason="", suggested_title=None,
                              created_at=self._clock.now(), decided_at=None, **kind)
        self._storage.add(record)
        return record

    def supersede_for(self, content_reference_id):
        live = [s for s in STATUSES if s != SUPERSEDED]
        for record in self._storage.find(statuses=live, content_reference_id=content_reference_id):
            self._storage.save(dataclasses.replace(record, status=SUPERSEDED))

    def skip(self, review_id, reason):
        record = skipped(self.get(review_id), reason, self._clock.now())
        self._storage.save(record)
        return record

    def rekey(self, old_key, new_key):
        for record in self._storage.find(content_reference_id=old_key):
            self._storage.save(dataclasses.replace(record, content_reference_id=new_key))

    def override(self, review_id, note):
        record = overridden(self.get(review_id), note, self._clock.now())
        self._storage.save(record)
        return record

    def get(self, review_id):
        record = self._storage.get(review_id)
        if record is None:
            raise NotFound(f"review {review_id}")
        return record

    def list(self, project_id, status=None, node_id=None):
        return self._storage.find(project_id=project_id, statuses=None if status is None else (status,),
                                  node_id=node_id)

    def blocking_in_project(self, project_id):
        return [r for r in self._storage.find(project_id=project_id, statuses=BLOCKING_STATUSES)
                if r.target_kind in GATING_KINDS]

    def take_next(self, project_id, reviewer):
        self.expire_leases(self._lease)
        record = self._storage.lock_oldest_pending(project_id)
        if record is None:
            return None
        record = dataclasses.replace(record, status=TAKEN, reviewer=reviewer, taken_at=self._clock.now())
        self._storage.save(record)
        return self._packets.build(record)

    def submit(self, review_id, reviewer, verdict):
        held = self._held(review_id, reviewer)
        outcome = decided_status(held.target_kind, verdict.passed)
        record = dataclasses.replace(held, status=outcome, verdict=outcome,
                                     reason=verdict.reason, suggested_title=verdict.suggested_title,
                                     findings=tuple(verdict.findings), reviewed_with=verdict.reviewed_with,
                                     decided_at=self._clock.now())
        self._storage.save(record)
        return record

    def release(self, review_id, reviewer):
        record = self._held(review_id, reviewer)
        self._storage.save(dataclasses.replace(record, status=PENDING, reviewer=None, taken_at=None))

    def expire_leases(self, older_than):
        expired = self._storage.taken_before(self._clock.now() - older_than)
        for record in expired:
            self._storage.save(dataclasses.replace(record, status=PENDING, reviewer=None, taken_at=None))
        return len(expired)

    def _held(self, review_id, reviewer) -> ReviewRecord:
        record = self.get(review_id)
        if record.status != TAKEN or record.reviewer != reviewer:
            holder = f"held by {record.reviewer}" if record.status == TAKEN else "not taken"
            raise Conflict(f"review {review_id} is {record.status} ({holder}); only its holder may decide or "
                           "release it")
        return record


def _judged(judged) -> dict:
    return {"judged_statement": judged.statement, "judged_references": tuple(judged.references),
            "because": judged.because}
