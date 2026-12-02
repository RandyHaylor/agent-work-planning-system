"""KnowledgeBases: the public interface of knowledge_base (roadmap step 12; user: "Restore the rule + build KBs").
Knowledge bases are separate from projects (not nodes, not a level) and exposed to projects by the admin. Each is a
nested wiki: pages with a title and a one-line summary, their text in the reference library, so the reader's toc /
get / lines / search / cite work on a page's reference id. Who may read or write is access's call, not this module's."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from .types import KnowledgeBase, Page, PageView, Toc


class KnowledgeBases(ABC):
    @abstractmethod
    def create(self, title: str, summary: str) -> KnowledgeBase:
        """Invalid when the title or summary is blank."""

    @abstractmethod
    def get(self, kb_id: int) -> KnowledgeBase:
        """NotFound when unknown."""

    @abstractmethod
    def list(self) -> list[KnowledgeBase]: ...

    @abstractmethod
    def set_exposed(self, kb_id: int, project_id: int, exposed: bool) -> KnowledgeBase: ...

    @abstractmethod
    def exposed_to(self, project_id: int) -> list[KnowledgeBase]: ...

    @abstractmethod
    def set_worker_default(self, kb_id: int, project_id: int, on: bool) -> KnowledgeBase:
        """Whether the project's workers see this KB by default (roadmap step 13). NotFound when unknown."""

    @abstractmethod
    def set_node_whitelist(self, node_id: int, kb_ids) -> list[KnowledgeBase]:
        """Replaces the node's whitelist (empty: none, its workers see the project defaults); returns it.
        NotFound when a KB is unknown."""

    @abstractmethod
    def node_whitelist(self, node_id: int) -> list[KnowledgeBase]:
        """The node's whitelist, oldest KB first; [] when it has none."""

    @abstractmethod
    def for_worker(self, project_id: int, node_id: int) -> list[KnowledgeBase]:
        """What a worker on the node sees: the node's whitelist if it has one, else the project's worker defaults."""

    @abstractmethod
    def for_planner(self, project_id: int, node_id: int) -> list[KnowledgeBase]:
        """What a planner's brief on the node names: KBs exposed to or defaulted in the project, or whitelisted on
        the node."""

    @abstractmethod
    def toc(self, kb_id: int) -> Toc:
        """Titles and summaries only, nested, oldest first."""

    @abstractmethod
    def page(self, kb_id: int, page_id: int) -> PageView:
        """NotFound when the page is not one of this knowledge base's."""

    @abstractmethod
    def write_page(self, kb_id: int, title: str, summary: str, body: str, parent_id: Optional[int] = None,
                   page_id: Optional[int] = None) -> Page:
        """A new page (under parent_id), or with page_id a new version of that page (its old text superseded).
        Invalid: blank title, summary blank or more than one line. NotFound: parent or page not of this KB."""

    @abstractmethod
    def page_reference_ids(self, kb_id: int) -> list[str]:
        """The current text of every page, oldest page first (what a search reads)."""
