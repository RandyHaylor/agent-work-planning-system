"""self_citation (private): an agent cites only text someone else wrote. User 2026-12-01: "An agent can't quote its own
authored node only other except an admin override"; captured evidence the agent triggered: "Yes, captured evidence
OK". So a `node` text the citer wrote and an `agent_text` the citer said are refused; captured commits, files and
command runs are not. citer None is an admin write (the override)."""
from __future__ import annotations

from typing import Optional

from planning_system.server.domain.references import ORIGIN_AGENT_TEXT, ORIGIN_NODE, AgentId, Reference

from .ports import TextAuthors


class SelfCitationRule:
    def __init__(self, authors: TextAuthors):
        self._authors = authors

    def problem(self, reference: Reference, citer: Optional[AgentId]) -> str:
        """Why citer may not cite reference, or "" when it may."""
        if citer is None:
            return ""
        if reference.origin == ORIGIN_NODE and citer in self._authors.text_authors(reference.id):
            return (f"{reference.id} is node text you wrote: an agent cites only what others wrote; cite the source "
                    "your text came from (only the admin may cite its own text)")
        if reference.origin == ORIGIN_AGENT_TEXT and reference.metadata.get("agent_id") == citer:
            return (f"{reference.id} is your own words (agent_text you said): an agent cites only what others wrote; "
                    "cite captured evidence (a run, commit or file) instead")
        return ""
