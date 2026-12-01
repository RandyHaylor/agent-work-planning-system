"""provenance_line: one line saying where a reference came from, built from its origin, owner and metadata (roadmap
step 11, build log #153: "The reviewer sees one line built from those fields"). One formatter per origin; an origin
without one gets the generic line, so every reference has a line."""
from __future__ import annotations

from typing import Callable, Mapping

from ..types import (ORIGIN_AGENT_TEXT, ORIGIN_COMMAND_RUN, ORIGIN_COMMIT, ORIGIN_DOCUMENT, ORIGIN_NODE,
                     ORIGIN_PROPOSAL_RESPONSE, ORIGIN_REPO_FILE, ORIGIN_USER_EXCHANGE, Reference)

SHORT_HASH = 12


def provenance_line(reference: Reference) -> str:
    formatter = _FORMATTERS.get(reference.origin, _generic)
    return " ".join(formatter(_Fields(reference.metadata), reference.owner or "unknown agent", reference).split())


class _Fields:
    """Metadata read leniently: a missing key reads as "?" so the line never fails."""

    def __init__(self, metadata: Mapping[str, str]):
        self._metadata = metadata

    def __getitem__(self, key: str) -> str:
        value = self._metadata.get(key)
        return "?" if value in (None, "") else str(value)

    def short(self, key: str) -> str:
        return self[key][:SHORT_HASH]


def _commit(f: _Fields, owner: str, _: Reference) -> str:
    return (f"Git commit {f.short('sha')} on branch {f['branch']} by {f['author_agent']} at {f['time']}: "
            f"\"{f['message']}\"; changed files: {f['changed_files']}. Copied from the repository by the local "
            f"client for {owner}.")


def _repo_file(f: _Fields, owner: str, _: Reference) -> str:
    return (f"File {f['path']} lines {f['lines']} as committed at commit {f.short('commit')} of repository "
            f"{f['repo']} (blob {f.short('blob_hash')}). Copied from the repository by the local client for {owner}.")


def _command_run(f: _Fields, owner: str, _: Reference) -> str:
    tree = " with uncommitted changes" if f["dirty"] == "true" else ""
    at = f"at commit {f.short('commit')}{tree}" if f["commit"] != "?" else "outside a git repository"
    return (f"Output of the command `{f['command']}`, run by the local client for {f['run_by']} in {f['cwd']} {at}, "
            f"exit code {f['exit_code']}, from {f['started_at']} to {f['ended_at']}.")


def _agent_text(f: _Fields, owner: str, _: Reference) -> str:
    return (f"Words of agent {f['agent_id']} ({f['role']} on node {f['node_id']}), recorded word for word by the "
            f"local client at {f['time']}: a statement by that agent, not evidence of what it says.")


def _user_exchange(f: _Fields, owner: str, _: Reference) -> str:
    return (f"The user's own message, captured by the local client from the user's session {f['session_id']} "
            "(any text before it is what the agent had said).")


def _proposal_response(f: _Fields, owner: str, _: Reference) -> str:
    return f"A response to a proposal on node {f['node_id']}, stored by the system."


def _node(f: _Fields, owner: str, _: Reference) -> str:
    return f"Text of an item written on node {f['node_id']}, stored by the system when it was written."


def _document(f: _Fields, owner: str, _: Reference) -> str:
    return (f"Document {f['locator']} ({f['content_type']}), fetched live and extracted ({f['strategy_used']}) by "
            f"the system when agent {owner} loaded it through the reader.")


def _generic(f: _Fields, owner: str, reference: Reference) -> str:
    fields = ", ".join(f"{key}={value}" for key, value in sorted(reference.metadata.items())) or "no metadata"
    return f"Origin {reference.origin}, owner {owner}: {fields}."


_FORMATTERS: dict[str, Callable[[_Fields, str, Reference], str]] = {
    ORIGIN_COMMIT: _commit, ORIGIN_REPO_FILE: _repo_file, ORIGIN_COMMAND_RUN: _command_run,
    ORIGIN_AGENT_TEXT: _agent_text, ORIGIN_USER_EXCHANGE: _user_exchange,
    ORIGIN_PROPOSAL_RESPONSE: _proposal_response, ORIGIN_NODE: _node, ORIGIN_DOCUMENT: _document,
}
