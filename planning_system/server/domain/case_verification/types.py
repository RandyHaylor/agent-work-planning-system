"""Types for case_verification."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

UNREVIEWED = "unreviewed"


@dataclass(frozen=True)
class ElementStatus:
    """The verification of one part: its latest live review, and whether it changed since it was submitted."""
    element_id: str
    status: str                      # pending | taken | passed | failed | overridden | unreviewed
    review_id: Optional[str] = None
    reason: str = ""
    draft: bool = True               # never submitted, or its type, statement or references changed since


@dataclass(frozen=True)
class ReviewHistoryEntry:
    """One review of a part, as the planner sees it (build log #138): what it judged and what it said."""
    review_id: str
    kind: str                        # element | supersede
    verdict: str                     # passed | failed once decided; else pending | taken | superseded
    superseded: bool                 # a later submit or close replaced it
    reason: str
    statement: str                   # the statement as it was put up for review
    references: tuple                # tuple[str, ...]: its own references then (citations "[ref:a-b]")
    created_at: datetime
    decided_at: Optional[datetime]
    override_note: str = ""          # the admin overrode this failed review, saying why (build log #142)
    because: str = ""                # why it was opened: submitted, changed, a re-review, a supersede (#143)


@dataclass(frozen=True)
class PartHistory:
    """A part of a node ("G1 Goal", "N4 Goal") and its reviews, oldest first."""
    element: str
    reviews: tuple                   # tuple[ReviewHistoryEntry, ...]
