"""AssuranceCases: the core's facade. One case per subject; every edit is checked before it is stored."""
from __future__ import annotations

import uuid
from typing import Callable, Optional

from .editing import CaseEditor
from .errors import CaseNotFound
from .model import AssuranceCase, Element
from .references import LocatorOnly, ReferenceProvider, ResolvedReference, resolve_references
from .store import CaseStore


class AssuranceCases:
    def __init__(self, store: CaseStore, references: Optional[ReferenceProvider] = None):
        """references: the host's provider for reading what references point at; without one they read as their
        raw locators."""
        self._store = store
        self._references = references or LocatorOnly()

    def references_of(self, element: Element) -> tuple[ResolvedReference, ...]:
        """The element's references as the injected provider reads them."""
        return resolve_references(self._references, element)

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
