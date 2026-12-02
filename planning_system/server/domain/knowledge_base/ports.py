"""Ports knowledge_base needs: its storage (Postgres impl in storage)."""
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from .types import KnowledgeBase, Page


class KnowledgeBaseStoragePort(ABC):
    @abstractmethod
    def add_knowledge_base(self, title: str, summary: str, created_at: datetime) -> KnowledgeBase: ...

    @abstractmethod
    def get_knowledge_base(self, kb_id: int) -> Optional[KnowledgeBase]: ...

    @abstractmethod
    def all_knowledge_bases(self) -> list[KnowledgeBase]:
        """Oldest first."""

    @abstractmethod
    def set_exposed(self, kb_id: int, project_id: int, exposed: bool) -> None: ...

    @abstractmethod
    def set_worker_default(self, kb_id: int, project_id: int, on: bool) -> None: ...

    @abstractmethod
    def set_node_whitelist(self, node_id: int, kb_ids: list[int]) -> None:
        """Replaces the node's whitelist; [] removes it."""

    @abstractmethod
    def add_page(self, kb_id: int, parent_id: Optional[int], title: str, summary: str, reference_id: str,
                 updated_at: datetime) -> Page: ...

    @abstractmethod
    def save_page(self, page: Page) -> None:
        """Replaces the page with the same id."""

    @abstractmethod
    def get_page(self, page_id: int) -> Optional[Page]: ...

    @abstractmethod
    def pages(self, kb_id: int) -> list[Page]:
        """Every page of the knowledge base, oldest first."""
