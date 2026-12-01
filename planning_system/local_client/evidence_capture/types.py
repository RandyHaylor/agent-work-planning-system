"""evidence_capture types (build log #150; spec 05-spec-references-and-reader.md section 5)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping

# The four captured origins and their metadata keys. They mirror the server's references.CAPTURED_EVIDENCE_FIELDS
# (the server checks them); the local client does not import the server.
ORIGIN_COMMIT = "commit"
ORIGIN_REPO_FILE = "repo_file"
ORIGIN_COMMAND_RUN = "command_run"
ORIGIN_AGENT_TEXT = "agent_text"
NO_OUTPUT = "(no output)"            # a command that printed nothing: the copy still needs a line to cite


@dataclass(frozen=True)
class CapturedEvidence:
    """One item to store as a reference copy: its text, origin, metadata (strings) and owner."""
    origin: str
    text: str
    metadata: Mapping[str, str]
    owner: str


@dataclass(frozen=True)
class CommitFacts:
    sha: str
    branch: str                      # "" when no local branch contains it
    subject: str                     # the first line of the message
    changed_files: tuple[str, ...]
    author: str                      # git author name
    time: str                        # commit time, ISO 8601
    shown_text: str                  # `git show --stat --patch`


@dataclass(frozen=True)
class FileFacts:
    repo_name: str
    commit: str
    path: str
    blob_hash: str
    text: str                        # the whole file as committed


@dataclass(frozen=True)
class TreeState:
    commit: str                      # "" outside a git repository
    dirty: bool


@dataclass(frozen=True)
class CommandOutcome:
    argv: tuple[str, ...]
    cwd: str
    exit_code: int
    output: str                      # stdout and stderr, interleaved as written
    started_at: datetime
    ended_at: datetime


@dataclass(frozen=True)
class AgentSession:
    """A task session this client started: who the agent is and its text messages, oldest first, word for word."""
    agent_id: str
    role: str
    node_id: int
    messages: tuple[str, ...]
