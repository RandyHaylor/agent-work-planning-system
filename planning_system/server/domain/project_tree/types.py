"""Types for project_tree: one generic node type, and content attached to a node."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

NodeId = int
AgentId = str
ReferenceId = str

ASSIGNED, IN_PROGRESS, DONE, ABANDONED = "assigned", "in_progress", "done", "abandoned"
STATES = (ASSIGNED, IN_PROGRESS, DONE, ABANDONED)

TECH_SPIKE, REQUIREMENT_REQUEST = "tech spike", "requirement request"
SUPPLEMENTARY_LABELS = frozenset({TECH_SPIKE, REQUIREMENT_REQUEST})
REVIEW = "review"   # the project's standing review task (build log #49)
# beside the level chain at any level; never take levels 1-4's one main slot (supplementary: user decision; review: #75)
SIDE_TASK_LABELS = SUPPLEMENTARY_LABELS | {REVIEW}

LINEAR_LEVELS = 4   # levels 1-4 form a straight line; branching starts at level 5

# fields update() may change; state, assignee, parent and position have their own operations
EDITABLE_FIELDS = frozenset({"title", "goal_statement", "level_label", "context_summary", "labels", "depends_on",
                             "branch", "preset"})


@dataclass(frozen=True)
class Node:
    id: NodeId
    parent_id: Optional[NodeId]      # None = a project (top-level node)
    position: int                    # order among siblings
    title: str                       # generic topic, no claims
    level_label: str                 # "what we're doing", ..., "build"
    state: str                       # "assigned" | "in_progress" | "done" | "abandoned"
    labels: frozenset                # descriptive, e.g. "tech spike", "requirement request", "review"
    context_summary: str             # general "what this accomplishes"; passes down to every node below
    last_verified: datetime
    depends_on: Optional[tuple]      # tuple[NodeId, ...]; None = the previous sibling
    assignee: Optional[AgentId]      # key into agent_registry
    branch: Optional[str]            # which branch the task's work is on
    goal_statement: str = ""         # the node's GSN Goal: the full claim, reviewed (the title stays brief)
    preset: Optional[str] = None     # the prompt_builder preset its worker's rules come from; None = default (#171)


@dataclass(frozen=True)
class ProjectCitation:
    """One citation inside one current content item of a node in a project."""
    node_id: NodeId
    content_reference_id: ReferenceId
    tags: frozenset
    citation: object                 # references.Citation (reference_id, start_line, end_line)


@dataclass(frozen=True)
class ElementFields:
    """A content item that is a GSN element (05-spec-gsn-node-tree.md). project_tree only stores these;
    node_argument reads them into the project's argument."""
    element_id: str                  # G1, S1, Sn1, C1, A1, J1: unique in the project, kept across replace
    gsn_type: str                    # Goal | Strategy | Solution | Context | Assumption | Justification
    references: tuple = ()           # the inline references (W3C Web Annotation dicts)
    under: Optional[str] = None      # the element of the same node it hangs under; None = the node's Goal


@dataclass(frozen=True)
class NodeContent:
    """One item on a node. Items with the same text share one stored reference, so the reference never names the item
    (build log #139): `item` does."""
    reference_id: ReferenceId        # text is a fixed reference (origin "node"); shared by items with the same text
    tags: frozenset                  # descriptive
    author: AgentId                  # who wrote it (agent id, or the role for a plain admin)
    status: str = "open"             # CONTENT_STATUSES; a property of the item, not a new type (build log #89)
    status_note: Optional[ReferenceId] = None   # the note item that resolved / withdrew it
    element: Optional[ElementFields] = None      # a GSN element; None = a plain item (a worker's proposal)
    number: Optional[int] = None     # the item's number on its node, given by storage when it is added

    @property
    def item(self) -> str:
        """What names this one item on its node: its element id, or for a proposal its number."""
        return self.element.element_id if self.element is not None else str(self.number)


def find_item(items, item: str) -> Optional[NodeContent]:
    """The one item `item` names among a node's items (an element id, or a proposal's number); None if none does."""
    return next((c for c in items if c.item == item), None)


CONTENT_OPEN, CONTENT_RESOLVED, CONTENT_WITHDRAWN = "open", "resolved", "withdrawn"
CONTENT_STATUSES = (CONTENT_OPEN, CONTENT_RESOLVED, CONTENT_WITHDRAWN)
CLOSED_CONTENT_STATUSES = frozenset({CONTENT_RESOLVED, CONTENT_WITHDRAWN})
