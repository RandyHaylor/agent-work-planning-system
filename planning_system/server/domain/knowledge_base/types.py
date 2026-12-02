"""Types for knowledge_base (roadmap step 12)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

KbId = int
PageId = int


@dataclass(frozen=True)
class KnowledgeBase:
    id: KbId
    title: str
    summary: str
    exposed_project_ids: frozenset = frozenset()    # the projects the admin exposed it to (planner writes)
    worker_default_project_ids: frozenset = frozenset()   # projects whose workers see it by default (step 13)
    whitelist_node_ids: frozenset = frozenset()     # nodes whose whitelist lists it (step 13)


@dataclass(frozen=True)
class Page:
    """One wiki page: its text lives in the reference library (origin knowledge_base)."""
    id: PageId
    kb_id: KbId
    parent_id: Optional[PageId]
    title: str
    summary: str                                    # one line, shown in the table of contents
    reference_id: str                               # the current text
    updated_at: datetime


@dataclass(frozen=True)
class TocEntry:
    page: Page
    children: tuple = ()                            # tuple[TocEntry, ...]


@dataclass(frozen=True)
class Toc:
    knowledge_base: KnowledgeBase
    entries: tuple = ()                             # top-level pages, oldest first, each with its children


@dataclass(frozen=True)
class PageView:
    page: Page
    text: str
    reference: object                               # references.Reference
