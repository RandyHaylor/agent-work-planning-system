"""ProjectTree: the one public interface of project_tree. No delete exists."""
from abc import ABC, abstractmethod
from typing import Iterable, Optional

from .types import AgentId, ElementFields, Node, NodeContent, NodeId, ProjectCitation, ReferenceId


class ProjectTree(ABC):
    # reading
    @abstractmethod
    def get(self, node_id: NodeId) -> Node: ...

    @abstractmethod
    def children(self, node_id: NodeId) -> list[Node]:
        """In position order."""

    @abstractmethod
    def ancestors(self, node_id: NodeId) -> list[Node]:
        """Root first."""

    @abstractmethod
    def content(self, node_id: NodeId) -> list[NodeContent]: ...

    @abstractmethod
    def ready_siblings(self, parent_id: NodeId) -> list[Node]:
        """Not done/abandoned, and everything in depends_on is done (abandoned ones skipped)."""

    @abstractmethod
    def citing_nodes(self, reference_id: ReferenceId) -> list[Node]:
        """Nodes whose content is that reference or whose content text cites it (build log #40)."""

    @abstractmethod
    def text_authors(self, reference_id: ReferenceId) -> frozenset[AgentId]:
        """The authors of every content item, on any node, whose text is that reference (a closing note is an item
        too); empty when no item holds it. For the self-citation rule (citation_enforcement.TextAuthors)."""

    @abstractmethod
    def project_citations(self, project_id: NodeId) -> list[ProjectCitation]:
        """Every citation in the current content items of the project's nodes (node id order, then item order)."""

    @abstractmethod
    def list_nodes(self, project_id: NodeId, state: Optional[str] = None) -> list[Node]:
        """Nodes in a project (the project node included), optionally by state (decision #17)."""

    # writing (each updates the summary or at least last_verified)
    @abstractmethod
    def create(self, parent_id: Optional[NodeId], title: str, level_label: str, context_summary: str,
               labels: Iterable[str] = (), depends_on: Optional[tuple] = None,
               position: Optional[int] = None, goal_statement: str = "") -> Node: ...

    @abstractmethod
    def insert_before(self, task_id: NodeId, title: str, labels: Iterable[str],
                      context_summary: str, goal_statement: str = "") -> Node:
        """Requirement request or tech spike: new sibling before the task, always added to its depends_on."""

    @abstractmethod
    def update(self, node_id: NodeId, **fields) -> Node: ...

    @abstractmethod
    def move(self, node_id: NodeId, new_parent_id: Optional[NodeId], position: int) -> Node: ...

    @abstractmethod
    def set_state(self, node_id: NodeId, state: str) -> Node: ...

    @abstractmethod
    def assign(self, node_id: NodeId, assignee: AgentId) -> Node:
        """Sets state to "assigned"."""

    @abstractmethod
    def add_content(self, node_id: NodeId, text: str, tags: Iterable[str], author: AgentId,
                    element: Optional[ElementFields] = None) -> NodeContent:
        """Stores text via ReferenceLibrary; records who wrote it (build log #86); element: its GSN fields when the
        item is a GSN element."""

    @abstractmethod
    def replace_content(self, node_id: NodeId, item: str,
                        new_text: str, tags: Optional[Iterable[str]] = None,
                        element: Optional[ElementFields] = None) -> NodeContent:
        """Only the item named (NodeContent.item: element id, or a proposal's number) changes: its text becomes a new
        reference, which supersedes the old one once no item still holds that text (build log #139); tags None keeps
        the old item's tags, element None its GSN fields. Keeps the author. NotFound when nothing is named."""

    @abstractmethod
    def set_content_status(self, node_id: NodeId, item: str, status: str,
                           note_reference_id: ReferenceId) -> NodeContent:
        """The named item only: open -> resolved / withdrawn, once; note_reference_id = the note item saying why
        (build log #89). Invalid for another status or an item already closed."""
