"""Public interface of local_client (facade used by cli), plus the ports it needs from quote_capture and the
harness installer. quote_capture is built separately (05-spec-quote-capture.md); these ports are the slice
of its interface LocalClient calls, so this module does not import it."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Optional, Sequence

from .review_mode import ReviewerChoice, ReviewModeInterface
from .task_runner import RunningSession, TaskStartRequest

ReferenceId = int


class ReferenceSyncPort(ABC):
    """quote_capture.ReferenceSync."""

    @abstractmethod
    def sync(self, local_exchange_id: str) -> ReferenceId: ...


class ExchangeReaderPort(ABC):
    """quote_capture's local cache reader (raw_input_log_reader)."""

    @abstractmethod
    def recent_exchanges(self, last: int) -> list[dict]: ...


class HookInstallerPort(ABC):
    """The harness's hook installer (Claude Code: harness_adapters/claude_code/install.py)."""

    @abstractmethod
    def install(self, settings_path: Optional[Path] = None) -> dict:
        """Adds the capture hooks to settings_path (default: the harness's user settings).
        Returns {"settings": path, "changed": bool}."""


class LocalClientInterface(ABC):

    @abstractmethod
    def install_hooks(self, settings_path: Optional[str] = None) -> dict:
        """`client install-hooks [--settings FILE]`: e.g. a project's <folder>/.claude/settings.json."""

    @abstractmethod
    def list_exchanges(self, last: int) -> list[dict]: ...

    @abstractmethod
    def cite_exchange(self, local_exchange_id: str) -> ReferenceId:
        """quote_capture.ReferenceSync: syncs exactly that exchange to the server."""

    # System-captured evidence (build log #153): each stores a reference copy with the quote key and returns the
    # server's {reference_id, citation, provenance}.
    @abstractmethod
    def evidence_commit(self, rev: str = "HEAD", repo: str = ".") -> dict: ...

    @abstractmethod
    def evidence_file(self, path: str, rev: str = "HEAD", lines: Optional[str] = None, repo: str = ".") -> dict: ...

    @abstractmethod
    def evidence_run(self, argv: Sequence[str], cwd: str = ".") -> dict:
        """Runs the command and stores its output; also returns exit_code and output."""

    @abstractmethod
    def evidence_messages(self, agent_id: str, last: int = 5) -> list[dict]:
        """The numbered text messages of a session this client started (nothing stored)."""

    @abstractmethod
    def evidence_agent_text(self, agent_id: str, number: int) -> dict: ...

    @abstractmethod
    def start_task(self, request: TaskStartRequest) -> str:
        """Returns the session id; async, does not block."""

    @abstractmethod
    def stop_task(self, agent_id: str) -> None: ...

    @abstractmethod
    def running_tasks(self) -> list[RunningSession]: ...

    @abstractmethod
    def ask_reviewer(self, question: str, context_paths: Sequence[Path] = ()) -> str: ...

    @abstractmethod
    def serve_reviews(self, project_id: int, backend: Optional[str] = None, model: Optional[str] = None,
                      poll_seconds: float = 5.0, once: bool = False, profile: Optional[str] = None,
                      granularity: Optional[str] = None) -> dict:
        """Review mode: takes the project's content reviews one at a time with the reviewer the profile names
        (default profile "local"); backend/model/granularity override the profile.
        once -> handles at most one and returns {"review_id": id or None}; else serves until SIGINT/SIGTERM
        (finishing the review in hand; a second signal aborts it) and returns {"stopped": True} (+ "aborted").
        Raises ClientHalted while the client is halted."""

    @abstractmethod
    def wait_node(self, project_id: int, node_id: int, timeout_seconds: float = 540) -> dict:
        """`planning wait`: blocks until the node's worker (started by this client) has exited and none of its
        reviews are pending or taken, or until the timeout. Returns {node_id, workers_running, open_reviews,
        failed_reviews, settled, timed_out} (build log #81)."""

    @abstractmethod
    def halt(self) -> dict:
        """`planning halt`: sets the halt marker, then kills every live process this client started (task sessions,
        review loops, reviewer processes), each by its whole process group, SIGTERM then SIGKILL after a short
        grace; waits for nothing to finish. Returns {"halted": True, "killed": [{agent_id, kind, pid, outcome}]}."""

    @abstractmethod
    def resume(self) -> dict:
        """`planning resume`: clears the halt marker so sessions can start again."""

    @abstractmethod
    def review_log(self, review_id: Optional[str] = None, last: int = 20) -> list[dict]:
        """`planning review log`: the newest review log records (oldest first), one review's when review_id is set."""


# (project_id, reviewer choice, poll_seconds) -> a review-mode loop
ReviewModeFactory = Callable[[int, ReviewerChoice, float], ReviewModeInterface]
