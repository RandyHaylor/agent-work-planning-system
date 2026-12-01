"""evidence_records: pure builders, captured facts -> the CapturedEvidence to store (text + metadata per origin)."""
from __future__ import annotations

import hashlib
import shlex
from datetime import datetime
from typing import Optional

from planning_system.errors import Invalid

from .types import (NO_OUTPUT, ORIGIN_AGENT_TEXT, ORIGIN_COMMAND_RUN, ORIGIN_COMMIT, ORIGIN_REPO_FILE, AgentSession,
                    CapturedEvidence, CommandOutcome, CommitFacts, FileFacts, TreeState)


def iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def commit_evidence(facts: CommitFacts, owner: str) -> CapturedEvidence:
    return CapturedEvidence(ORIGIN_COMMIT, facts.shown_text, {
        "sha": facts.sha, "branch": facts.branch, "message": facts.subject,
        "changed_files": ",".join(facts.changed_files), "author_agent": facts.author, "time": facts.time}, owner)


def repo_file_evidence(facts: FileFacts, lines: Optional[str], owner: str) -> CapturedEvidence:
    """lines "a-b" (1-based, inclusive) or None for the whole file."""
    text = facts.text.rstrip("\n")
    if lines:
        start, end = parse_line_range(lines)
        all_lines = text.splitlines()
        if end > len(all_lines):
            raise Invalid(f"{facts.path} has {len(all_lines)} lines; asked for {lines}")
        text = "\n".join(all_lines[start - 1:end])
    return CapturedEvidence(ORIGIN_REPO_FILE, text, {
        "repo": facts.repo_name, "commit": facts.commit, "path": facts.path, "lines": lines or "all",
        "blob_hash": facts.blob_hash}, owner)


def parse_line_range(lines: str) -> tuple[int, int]:
    try:
        start, end = (int(part) for part in lines.split("-", 1))
    except ValueError:
        raise Invalid(f"lines must look like 3-10, not {lines!r}") from None
    if start < 1 or end < start:
        raise Invalid(f"bad line range {lines!r}")
    return start, end


def command_run_evidence(outcome: CommandOutcome, tree: TreeState, run_by: str) -> CapturedEvidence:
    text = outcome.output.rstrip("\n") or NO_OUTPUT
    return CapturedEvidence(ORIGIN_COMMAND_RUN, text, {
        "command": shlex.join(outcome.argv), "cwd": outcome.cwd, "commit": tree.commit,
        "dirty": "true" if tree.dirty else "false", "exit_code": str(outcome.exit_code),
        "output_sha256": hashlib.sha256(outcome.output.encode()).hexdigest(), "run_by": run_by,
        "started_at": iso(outcome.started_at), "ended_at": iso(outcome.ended_at)}, run_by)


def agent_text_evidence(session: AgentSession, number: int, captured_at: datetime) -> CapturedEvidence:
    """Message `number` (1 = oldest) of the agent's session, word for word; owned by the agent who said it."""
    if not 1 <= number <= len(session.messages):
        raise Invalid(f"agent {session.agent_id} has messages 1-{len(session.messages)}, not {number}")
    return CapturedEvidence(ORIGIN_AGENT_TEXT, session.messages[number - 1], {
        "agent_id": session.agent_id, "role": session.role, "node_id": str(session.node_id),
        "time": iso(captured_at), "verbatim": "true"}, session.agent_id)
