"""Ports node_argument needs: where the hand-added links are kept. The tree and the reference library are
collaborators (project_tree.ProjectTree, references.ReferenceLibrary)."""
from __future__ import annotations

from abc import ABC, abstractmethod

from .types import ArgumentLink


class ArgumentLinkStoragePort(ABC):
    @abstractmethod
    def add(self, link: ArgumentLink) -> None:
        """Idempotent."""

    @abstractmethod
    def remove(self, link: ArgumentLink) -> bool:
        """False when there was no such link."""

    @abstractmethod
    def for_project(self, project_id: int) -> list[ArgumentLink]:
        """In the order they were added."""
