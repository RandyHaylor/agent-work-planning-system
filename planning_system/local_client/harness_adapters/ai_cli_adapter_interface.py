"""Abstract interface that any AI-CLI adapter must implement.

The source-of-truth core depends only on this interface; concrete adapters
(e.g. Claude Code) implement it. This is what makes the system AI-CLI-portable.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable, Optional

from .types import HeadlessSessionSpec


class PersistentReviewerSessionHandle(ABC):
    """Opaque handle to a long-lived reviewer subprocess/session."""

    @property
    @abstractmethod
    def session_id(self) -> str: ...

    @abstractmethod
    def send_prompt_and_await_response(self, prompt_text: str) -> str: ...

    @abstractmethod
    def is_alive(self) -> bool: ...

    @abstractmethod
    def terminate(self) -> None: ...


class AiCliAdapterInterface(ABC):
    @abstractmethod
    def get_current_session_id(self) -> str: ...

    @abstractmethod
    def register_user_prompt_submit_hook(
        self, hook_callable: Callable[[dict[str, Any]], dict[str, Any]]
    ) -> None: ...

    @abstractmethod
    def inject_into_next_user_turn(self, injection_text: str) -> None: ...

    @abstractmethod
    def inject_into_subagent_spawn(self, injection_text: str) -> None: ...

    @abstractmethod
    def spawn_persistent_reviewer_session(
        self,
        priming_prompt_text: str,
        allowed_read_paths: list[str],
        allowed_tool_names: list[str],
        reviewer_model_name: str,
        streaming_event_appender: Optional[Callable[[str, str], None]] = None,
    ) -> PersistentReviewerSessionHandle: ...

    # Added for the planning system (planning/05-spec-local-client.md): task sessions the planner starts.
    @abstractmethod
    def spawn_headless_session(
        self, spec: HeadlessSessionSpec
    ) -> PersistentReviewerSessionHandle: ...

    # Roadmap step 12: a worker whose escalation was answered resumes its earlier session when it still exists.
    @abstractmethod
    def session_available(self, session_id: str) -> bool:
        """True when the harness can still resume that earlier session (its transcript exists)."""

    # Build log #153: an agent's own words, captured word for word as agent_text evidence.
    @abstractmethod
    def session_messages(self, session_id: str) -> list[str]:
        """The text messages a headless session spawned by this adapter wrote, oldest first, word for word
        (tool calls and their results left out); [] when there is no such session log."""
