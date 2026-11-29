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
EDITABLE_FIELDS = frozenset({"title", "level_label", "context_summary", "labels", "depends_on", "branch"})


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


@dataclass(frozen=True)
class ProjectCitation:
    """One citation inside one current content item of a node in a project."""
    node_id: NodeId
    content_reference_id: ReferenceId
    tags: frozenset
    citation: object                 # references.Citation (reference_id, start_line, end_line)


@dataclass(frozen=True)
class NodeContent:
    reference_id: ReferenceId        # text is a fixed reference (origin "node")
    tags: frozenset                  # descriptive
    author: Optional[AgentId] = None  # who wrote it (agent id, or the role for a plain admin); None = before #86
    status: str = "open"             # CONTENT_STATUSES; a property of the item, not a new type (build log #89)
    status_note: Optional[ReferenceId] = None   # the note item that resolved / withdrew it


CONTENT_OPEN, CONTENT_RESOLVED, CONTENT_WITHDRAWN = "open", "resolved", "withdrawn"
CONTENT_STATUSES = (CONTENT_OPEN, CONTENT_RESOLVED, CONTENT_WITHDRAWN)
CLOSED_CONTENT_STATUSES = frozenset({CONTENT_RESOLVED, CONTENT_WITHDRAWN})
