"""AssuranceCases: the core's facade. One case per subject; every edit is checked before it is stored."""
from __future__ import annotations

import uuid
from typing import Callable, Optional

from .editing import CaseEditor
from .errors import CaseNotFound
from .model import AssuranceCase
from .store import CaseStore


class AssuranceCases:
    def __init__(self, store: CaseStore):
        self._store = store

    def get(self, case_id: str) -> AssuranceCase:
        case = self._store.get(case_id)
        if case is None:
            raise CaseNotFound(f"no assurance case {case_id}")
        return case

    def for_subject(self, subject: str) -> Optional[AssuranceCase]:
        return self._store.find_by_subject(subject)

    def open(self, subject: str) -> AssuranceCase:
        """The subject's case, or a new empty one (stored)."""
        case = self.for_subject(subject)
        if case is None:
            case = AssuranceCase(f"case-{uuid.uuid4().hex[:12]}", subject)
            self._store.save(case)
        return case

    def edit(self, subject: str, change: Callable[[CaseEditor], CaseEditor]) -> AssuranceCase:
        """Applies change to the subject's case (opened if new); stores and returns the result. Nothing is stored
        when the change raises."""
        case = change(CaseEditor(self.open(subject))).case()
        self._store.save(case)
        return case
