"""Public interface of evidence_capture (build log #153): the local client captures evidence about our own work and
stores each item as a reference copy. Agents never supply the stored text: the client runs git, runs the command or
reads the agent's session log itself."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional, Sequence


class EvidenceCaptureInterface(ABC):

    @abstractmethod
    def commit(self, rev: str = "HEAD", repo: str = ".") -> dict:
        """`git show` of the commit -> origin commit. Returns the server's {reference_id, citation, provenance}."""

    @abstractmethod
    def repo_file(self, path: str, rev: str = "HEAD", lines: Optional[str] = None, repo: str = ".") -> dict:
        """The file's lines as committed at rev ("a-b", or the whole file) -> origin repo_file."""

    @abstractmethod
    def command_run(self, argv: Sequence[str], cwd: str = ".") -> dict:
        """Runs the command, stores its output -> origin command_run; also returns exit_code and output."""

    @abstractmethod
    def agent_messages(self, agent_id: str, last: int = 5) -> list[dict]:
        """The agent's last text messages, numbered (1 = oldest), from the session this client started."""

    @abstractmethod
    def agent_text(self, agent_id: str, number: int) -> dict:
        """Message `number` of the agent, word for word -> origin agent_text (owner: that agent)."""
