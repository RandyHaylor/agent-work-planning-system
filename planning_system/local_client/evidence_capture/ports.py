"""Ports evidence_capture needs: git, a command runner, the agent sessions this client started, the server (with the
quote key) and who is capturing."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from .types import AgentSession, CapturedEvidence, CommandOutcome, CommitFacts, FileFacts, TreeState


class GitPort(ABC):
    @abstractmethod
    def commit(self, repo: str, rev: str) -> CommitFacts: ...

    @abstractmethod
    def file_at(self, repo: str, rev: str, path: str) -> FileFacts:
        """The file as committed at rev (never the working copy). Raises NotFound."""

    @abstractmethod
    def tree_state(self, cwd: str) -> TreeState:
        """HEAD and whether the working tree has changes; commit "" outside a repository."""


class CommandExecutorPort(ABC):
    @abstractmethod
    def run(self, argv: Sequence[str], cwd: str) -> CommandOutcome: ...


class AgentSessionsPort(ABC):
    @abstractmethod
    def session(self, agent_id: str) -> AgentSession:
        """Raises NotFound for an agent this client never started."""


class EvidenceServerPort(ABC):
    @abstractmethod
    def store(self, evidence: CapturedEvidence) -> dict:
        """POST /references/captured with the install's quote key -> {reference_id, citation, provenance, ...}."""


class CapturingAgentPort(ABC):
    @abstractmethod
    def agent_id(self) -> str:
        """The agent whose token runs this command (GET /me)."""
