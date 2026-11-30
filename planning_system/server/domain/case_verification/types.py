"""Types for case_verification."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

UNREVIEWED = "unreviewed"


@dataclass(frozen=True)
class ElementStatus:
    """The verification of one part: its latest live review, and whether it changed since it was submitted."""
    element_id: str
    status: str                      # pending | taken | passed | failed | unreviewed
    review_id: Optional[str] = None
    reason: str = ""
    draft: bool = True               # never submitted, or its type, statement or references changed since
