"""Ports of citation_enforcement."""
from typing import Protocol

from planning_system.server.domain.references import AgentId, ReferenceId


class TextAuthors(Protocol):
    """Who wrote a node text (ProjectTree satisfies it)."""

    def text_authors(self, reference_id: ReferenceId) -> frozenset[AgentId]:
        """The authors of every content item whose text is that reference; empty when none holds it."""
