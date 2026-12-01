"""CaseVerification: the wrapper that verifies the project's GSN argument (the node tree) from outside the
assurance_case core. It reads the argument through node_argument, puts each submitted part up for review in the
review ledger, and reports each part's verdict and whether it is a draft. The core knows nothing of it."""
from __future__ import annotations

from abc import ABC, abstractmethod

from .types import ElementStatus


class CaseVerification(ABC):
    @abstractmethod
    def submit(self, project_id: int, node_id: int) -> list:
        """Draft, then submit: every part of the node (its Goal, its open elements) that changed since its latest
        live element review, or never had one, gets its older reviews superseded and one new element review. Each
        submitted, non-draft element of this node or of the direct parent node with an opened part directly
        SupportedBy it (e.g. G1 under the node's Goal, or the child's Goal) or InContextOf it (a Context, Assumption or
        Justification, build log #143) is re-reviewed the same way, once. Each record says why it was opened.
        Returns the opened records."""

    @abstractmethod
    def statuses(self, argument) -> dict[str, ElementStatus]:
        """Element id -> its current verification and whether it is a draft."""

    @abstractmethod
    def history(self, project_id: int, element_id: str) -> tuple:
        """Every element and supersede review of the part, oldest first, as ReviewHistoryEntry: verdict, reason and the
        statement and references it judged (build log #138). () when it never had one."""

    @abstractmethod
    def node_histories(self, node_id: int) -> tuple:
        """The node's parts (its Goal, then its open elements), each as a PartHistory with its history."""

    @abstractmethod
    def draft_nodes(self, project_id: int) -> list[int]:
        """The project's nodes with a draft part (abandoned nodes and review tasks are not counted)."""

    @abstractmethod
    def record_citations(self, project_id: int, node_id: int, element) -> None:
        """element: the project_tree.ElementFields just written; its citation list rows are rewritten."""

    @abstractmethod
    def forget(self, project_id: int, element_id: str) -> None:
        """The element was closed: its citation rows go and its reviews are superseded."""

    @abstractmethod
    def rename(self, project_id: int, old_id: str, new_id: str) -> None:
        """The element got a new id (its type changed, build log #143): its reviews follow it (history kept); its old
        citation rows go (the caller records them under the new id when it stores the element)."""

    @abstractmethod
    def reverify_citing(self, project_id: int, old_reference_id: str, new_reference_id: str) -> list:
        """A reference was superseded: every submitted element with it in its evidence scope gets a supersede
        review against the newer one. Returns the opened records."""

    @abstractmethod
    def project_citations(self, project_id: int) -> list:
        """Every citation written on the project's elements, as project_tree ProjectCitation rows
        (content_reference_id = the element key)."""
