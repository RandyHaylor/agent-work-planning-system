"""ReviewLedger: the one public interface of content_review. Owns review records and who holds them;
never writes nodes. Pull model: reviewers take the oldest pending record (never two at once)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import timedelta
from typing import Optional

from .types import JudgedSubject, ReviewPacket, ReviewRecord, Verdict


class ReviewLedger(ABC):
    @abstractmethod
    def open_element(self, project_id: int, node_id: int, element_key: str, subject_version: str,
                     judged: JudgedSubject) -> ReviewRecord:
        """A new pending record for one GSN element of the argument (a node's Goal or a content element, build log
        #124); subject_version: the fingerprint of what was submitted; judged: its statement and references as
        submitted, kept on the record (#138). Its packet reads the subject through the subject reader the ledger was
        given. Gates new nodes."""

    @abstractmethod
    def for_item(self, content_reference_id: str) -> list[ReviewRecord]:
        """Every record about that element key, oldest first."""

    @abstractmethod
    def open_supersede(self, project_id: int, node_id: int, content_reference_id: str,
                       replaces_reference_id: str, against_reference_id: str,
                       judged: JudgedSubject) -> ReviewRecord:
        """A supersede review (build log #100): the element's evidence cites replaces_reference_id, which
        against_reference_id has superseded; does its claim still hold given the newer reference? Gates new nodes."""

    @abstractmethod
    def open_quote_check(self, project_id: int, node_id: int, content_reference_id: str,
                         new_quote_reference_id: str) -> ReviewRecord:
        """The all-quotes check (supersede spec 2): does the new user quote change any user quote cited in the
        project? content_reference_id = the element that first cites it here. Never gates."""

    @abstractmethod
    def open_gap_check(self, project_id: int, node_id: int, content_reference_id: str,
                       subject_version: str) -> ReviewRecord:
        """The gap check before a task starts (roadmap step 12): can the work be done from the task's worker brief
        alone, and what is missing? subject_version: the fingerprint of that brief. Its packet carries the brief as
        it is when taken. Failed = gaps found (in findings). Never gates new nodes; it gates the task's start."""

    @abstractmethod
    def supersede_for(self, content_reference_id: str) -> None:
        """Every not-yet-superseded record of that element -> superseded (resubmitted or closed); a decided record
        keeps its verdict and reason."""

    @abstractmethod
    def skip(self, review_id: str, reason: str) -> ReviewRecord:
        """A pending record decided without a reviewer because its check is switched off in config (build log #144):
        status and verdict skipped, which does not gate. Conflict unless pending."""

    @abstractmethod
    def rekey(self, old_key: str, new_key: str) -> None:
        """Every record of the old element key now belongs to the new key (the element got a new id when its type
        changed, build log #143), so its history follows it."""

    @abstractmethod
    def override(self, review_id: str, note: str) -> ReviewRecord:
        """The admin overrides a failed review (roadmap step 4, build log #142): status -> overridden (no longer
        gating), verdict and reason kept, the note stored. Conflict unless the record is failed and of a gating kind;
        Invalid when the note is blank; NotFound when unknown."""

    @abstractmethod
    def get(self, review_id: str) -> ReviewRecord:
        """NotFound when unknown."""

    @abstractmethod
    def list(self, project_id: int, status: Optional[str] = None,
             node_id: Optional[int] = None) -> list[ReviewRecord]:
        """Oldest first."""

    @abstractmethod
    def blocking_in_project(self, project_id: int) -> list[ReviewRecord]:
        """The project's pending, taken or failed reviews of a gating kind, oldest first: while any exist no new node
        may be added (build log #99). Quote checks never block."""

    @abstractmethod
    def take_next(self, project_id: int, reviewer: str) -> Optional[ReviewPacket]:
        """Expires old leases, then takes the oldest pending record (SKIP LOCKED); None when empty."""

    @abstractmethod
    def submit(self, review_id: str, reviewer: str, verdict: Verdict) -> ReviewRecord:
        """Only the holder of a taken record; Conflict otherwise."""

    @abstractmethod
    def release(self, review_id: str, reviewer: str) -> None:
        """Back to pending; only the holder (Conflict otherwise)."""

    @abstractmethod
    def expire_leases(self, older_than: timedelta) -> int:
        """Taken longer than older_than -> pending; returns how many."""
