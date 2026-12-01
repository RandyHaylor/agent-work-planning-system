"""Public interfaces of references: the permanent ReferenceLibrary and the per-agent TempCache.

Reading the cache (load, toc, get, search, json) belongs to the copied-in reader (fastReader), not here.
"""
from abc import ABC, abstractmethod
from typing import Mapping, Optional

from .types import AgentId, CacheId, Citation, NodeId, Reference, ReferenceId, TempCacheEntry


class ReferenceLibrary(ABC):
    @abstractmethod
    def get(self, ref_id: ReferenceId, follow_superseded: bool = True) -> Reference: ...

    @abstractmethod
    def read_lines(self, ref_id: ReferenceId, start: int, end: int) -> str:
        """Lines start..end (1-based, inclusive) of that fixed item."""

    @abstractmethod
    def store_user_exchange(self, session_id: str, user_message: str, pre_text: str,
                            captured_at: str) -> Reference:
        """Same content returns the same reference. captured_at: when the user said it (ISO 8601 with a time zone),
        kept in the metadata; said-time order decides supersede direction. Raises Invalid on a bad time."""

    @abstractmethod
    def store_captured_evidence(self, origin: str, text: str, metadata: Mapping[str, str],
                                owner: AgentId) -> Reference:
        """A commit / repo_file / command_run / agent_text copy the local client captured (build log #153): the
        origin's metadata keys exactly; always a new reference. Raises Invalid otherwise."""

    @abstractmethod
    def store_proposal_response(self, node_id: NodeId, text: str, captured_at: str) -> Reference: ...

    @abstractmethod
    def store_node_text(self, text: str, node_id: NodeId,
                        replaces: Optional[ReferenceId] = None) -> Reference:
        """With replaces: the old reference is superseded by the new one."""

    @abstractmethod
    def store_knowledge_base_text(self, text: str, kb_id: int,
                                  replaces: Optional[ReferenceId] = None) -> Reference:
        """A knowledge base page's text (origin knowledge_base, metadata kb_id; roadmap step 12). With replaces: the
        page's old text is superseded by the new one."""

    @abstractmethod
    def render(self, citation: Citation) -> str:
        """Server-rendered quoted text of the cited lines; raises Invalid for a bad pointer."""

    @abstractmethod
    def supersede(self, old_id: ReferenceId, new_id: ReferenceId) -> None: ...


class Reader(ABC):
    """The reader's commands (fastReader + quick-json-reader) for one acting principal, over its temp
    cache and the references it may read (build log #40: the Reader service in Services). Ids are
    temp cache ids or reference ids. Results are the reader views as JSON-able dicts."""

    @abstractmethod
    def load(self, principal, source, strategy: Optional[str] = None, line_start: Optional[int] = None,
             line_count: Optional[int] = None) -> list:
        """Fetch live -> extract -> the principal's temp cache. [{cache_id, toc, strategy_used, metadata, ...}]"""

    @abstractmethod
    def toc(self, principal, item_id: str) -> dict: ...

    @abstractmethod
    def get(self, principal, item_id: str, params: Mapping[str, object]) -> dict: ...

    @abstractmethod
    def search(self, principal, terms: str, item_ids, options: Mapping[str, object]) -> dict: ...

    @abstractmethod
    def json(self, principal, item_id: str, flags) -> dict: ...

    @abstractmethod
    def lines(self, principal, item_id: str, start: Optional[int], end: Optional[int]) -> dict: ...

    @abstractmethod
    def cite(self, principal, item_id: str, start_line: int, end_line: int) -> Citation:
        """Moves a temp item into references keeping its id; a reference id is just cited."""


class TempCache(ABC):
    """temp_cache_lifecycle: per-agent temp cache; cite moves an item into references; TTL purge."""

    @abstractmethod
    def put(self, owner: AgentId, text: str, metadata: Mapping[str, str]) -> TempCacheEntry: ...

    @abstractmethod
    def get(self, cache_id: CacheId) -> TempCacheEntry: ...

    @abstractmethod
    def cite(self, cache_id: CacheId, start_line: int, end_line: int) -> Citation:
        """Moves the item into references keeping its id (or the existing id for identical content)."""

    @abstractmethod
    def purge_expired(self) -> int:
        """Removes entries older than the TTL; returns how many."""
