"""ReferenceProvider: the port a host injects so the core can show what a reference points at. LocatorOnly is the
default: it knows nothing, so a reference reads as its own locator."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..model import Reference


class ReferenceProvider(ABC):
    @abstractmethod
    def resolve(self, reference: Reference) -> str:
        """The text the reference points at."""

    @abstractmethod
    def is_current(self, reference: Reference) -> bool:
        """False when the host knows the referenced text has been replaced by a newer one."""

    @abstractmethod
    def describe(self, reference: Reference) -> str:
        """A short label for the reference."""


class LocatorOnly(ReferenceProvider):
    def resolve(self, reference):
        return reference.locator()

    def is_current(self, reference):
        return True

    def describe(self, reference):
        return reference.locator()
