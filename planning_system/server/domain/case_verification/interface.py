"""CaseVerification: the wrapper that verifies a GSN assurance case from outside the assurance_case core. It reads
cases through the core's interface, puts each element up for review in the review ledger, and reports each element's
verdict. The core knows nothing of it."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from assurance_case import AssuranceCase

from .types import ElementStatus


class CaseVerification(ABC):
    @abstractmethod
    def sync(self, project_id: int, node_id: int, before: Optional[AssuranceCase], after: AssuranceCase) -> list:
        """After an edit: every element whose type, statement, flags or evidence changed gets its old reviews
        superseded and a new case_element review; removed elements' reviews are superseded. Returns the opened
        records."""

    @abstractmethod
    def statuses(self, case: AssuranceCase) -> dict[str, ElementStatus]:
        """Element id -> its current verification."""

    @abstractmethod
    def reverify_citing(self, project_id: int, reference_id: str) -> list:
        """A reference was superseded: every element of the project's cases with it in its evidence scope is
        reviewed again (its packet reads the newer version). Returns the opened records."""

    @abstractmethod
    def project_citations(self, project_id: int) -> list:
        """Every citation written in the project's cases, as project_tree ProjectCitation rows
        (content_reference_id = the element key)."""
