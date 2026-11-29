"""ResolvedReference: one reference as the provider reads it (label, text, current)."""
from __future__ import annotations

from dataclasses import dataclass

from ..model import Element, Reference
from .provider import ReferenceProvider


@dataclass(frozen=True)
class ResolvedReference:
    reference: Reference
    label: str
    text: str
    current: bool


def resolve_references(provider: ReferenceProvider, element: Element) -> tuple[ResolvedReference, ...]:
    return tuple(ResolvedReference(r, provider.describe(r), provider.resolve(r), provider.is_current(r))
                 for r in element.references)
