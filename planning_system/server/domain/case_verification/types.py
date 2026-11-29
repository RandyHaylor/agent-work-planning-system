"""Types for case_verification."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

UNREVIEWED = "unreviewed"


@dataclass(frozen=True)
class ElementStatus:
    """The verification of one element: its latest review that was opened for the element as it stands now."""
    element_id: str
    status: str                      # pending | taken | passed | failed | unreviewed
    review_id: Optional[str] = None
    reason: str = ""
