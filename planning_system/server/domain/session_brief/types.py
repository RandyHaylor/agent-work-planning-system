"""Types for session_brief."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

NodeId = int

WORKER, PLANNER = "worker", "planner"
BRIEF_ROLES = (WORKER, PLANNER)


@dataclass(frozen=True)
class SessionBrief:
    node_id: NodeId
    role: str
    text: str                        # plain text, the whole start prompt of a session


@dataclass(frozen=True)
class NodeLine:
    """What a brief shows of a node: never its content, only who it is and its summary."""
    id: NodeId
    title: str
    level_label: str
    summary: str
    branch: Optional[str] = None     # the task's branch, set on assign (build log #91)
    goal_statement: str = ""         # the node's GSN Goal (build log #124)


@dataclass(frozen=True)
class Quote:
    citation: str                    # "[ref:start-end]"
    text: str                        # the cited lines


@dataclass(frozen=True)
class ContentLine:
    tags: tuple                      # tuple[str, ...]
    text: str
    quotes: tuple                    # tuple[Quote, ...]: an element's references, or a proposal's inline citations
    element: str = ""                # "G1 Goal" for a GSN element; "" for a proposal


@dataclass(frozen=True)
class KnowledgeBaseLine:
    """A knowledge base the brief's reader may use: named in a brief, never its content (roadmap step 12)."""
    id: int
    title: str
    summary: str
    marks: tuple = ()                # planner brief only: "worker default", "whitelisted on this node" (step 13)


@dataclass(frozen=True)
class BriefFacts:
    node: NodeLine
    project: NodeLine                # the node itself when it is a project
    ancestors: tuple                 # tuple[NodeLine, ...] root first, abandoned left out
    content: tuple                   # tuple[ContentLine, ...] the node's own content
    user_quotes: tuple               # tuple[Quote, ...] user quotes cited anywhere in the project
    level_names: tuple               # tuple[str, ...] the planning levels, from the shipped guidance
    review_history: tuple = ()       # planner only: the node's parts, each with .element and .reviews (#138)
    knowledge_bases: tuple = ()      # tuple[KnowledgeBaseLine, ...] exposed to the project (roadmap step 12)
