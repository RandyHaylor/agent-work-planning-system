"""ReviewLedger: the one public interface of content_review. Owns review records and who holds them;
never writes nodes. Pull model: reviewers take the oldest pending record (never two at once)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import timedelta
from typing import Optional

from .types import ReviewPacket, ReviewRecord, Verdict


class ReviewLedger(ABC):
    @abstractmethod
    def open(self, project_id: int, node_id: int, content_reference_id: str) -> ReviewRecord:
        """A new pending record for one content item."""

    @abstractmethod
    def open_case_element(self, project_id: int, node_id: int, element_key: str,
                          subject_version: str) -> ReviewRecord:
        """A new pending record for one assurance-case element (case_verification, build log #106); its packet is
        built by the case_element packet builder the ledger was given. Gates new nodes like a content review."""

    @abstractmethod
    def for_item(self, content_reference_id: str) -> list[ReviewRecord]:
        """Every record about that item (content item or element key), oldest first."""

    @abstractmethod
    def open_supersede(self, project_id: int, node_id: int, content_reference_id: str,
                       replaces_reference_id: str, against_reference_id: str) -> ReviewRecord:
        """A supersede review (build log #100): the item cites replaces_reference_id, which against_reference_id has
        superseded; does the item's claim still hold given the newer reference? Gates new nodes like a content
        review."""

    @abstractmethod
    def open_quote_check(self, project_id: int, node_id: int, content_reference_id: str,
                         new_quote_reference_id: str) -> ReviewRecord:
        """The all-quotes check (supersede spec 2): does the new user quote change any user quote cited in the
        project? content_reference_id = the item that first cites it here. Never gates."""

    @abstractmethod
    def supersede_for(self, content_reference_id: str) -> None:
        """Every not-yet-superseded record of that content item -> superseded (on replace_content)."""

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
