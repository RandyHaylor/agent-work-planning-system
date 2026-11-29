"""references: reading an element's references through a provider the host injects. The core never resolves a
reference itself and never judges one; a host that knows what its references point at supplies a ReferenceProvider.
Without one, references read as their raw locators."""
from .provider import LocatorOnly, ReferenceProvider
from .resolved import ResolvedReference, resolve_references

__all__ = ["LocatorOnly", "ReferenceProvider", "ResolvedReference", "resolve_references"]
