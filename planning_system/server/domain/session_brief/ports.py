"""Collaborators session_brief reads through (their public interfaces are its ports)."""
from abc import ABC, abstractmethod

from planning_system.server.domain.project_tree import ProjectTree
from planning_system.server.domain.references import ReferenceLibrary


class ReviewHistoryPort(ABC):
    """The node's parts and their review histories (case_verification satisfies it, build log #138)."""

    @abstractmethod
    def node_histories(self, node_id: int) -> tuple:
        """One entry per part (its Goal, then its open elements): .element ("G1 Goal") and .reviews, oldest first,
        each with .kind, .verdict, .superseded, .reason, .statement, .references."""


__all__ = ["ProjectTree", "ReferenceLibrary", "ReviewHistoryPort"]
