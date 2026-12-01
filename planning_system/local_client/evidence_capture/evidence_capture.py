"""EvidenceCapture: capture -> build the copy -> store it with the quote key. One method per evidence kind."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Optional, Sequence

from .evidence_records import agent_text_evidence, command_run_evidence, commit_evidence, repo_file_evidence
from .interface import EvidenceCaptureInterface
from .ports import AgentSessionsPort, CapturingAgentPort, CommandExecutorPort, EvidenceServerPort, GitPort


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EvidenceCapture(EvidenceCaptureInterface):

    def __init__(self, git: GitPort, executor: CommandExecutorPort, sessions: AgentSessionsPort,
                 server: EvidenceServerPort, capturing_agent: CapturingAgentPort,
                 clock: Callable[[], datetime] = _utc_now):
        self._git, self._executor, self._sessions = git, executor, sessions
        self._server, self._capturing_agent, self._clock = server, capturing_agent, clock

    def commit(self, rev="HEAD", repo="."):
        return self._server.store(commit_evidence(self._git.commit(repo, rev), self._capturing_agent.agent_id()))

    def repo_file(self, path, rev="HEAD", lines: Optional[str] = None, repo="."):
        facts = self._git.file_at(repo, rev, path)
        return self._server.store(repo_file_evidence(facts, lines, self._capturing_agent.agent_id()))

    def command_run(self, argv: Sequence[str], cwd="."):
        run_by = self._capturing_agent.agent_id()
        outcome = self._executor.run(argv, cwd)
        stored = self._server.store(command_run_evidence(outcome, self._git.tree_state(cwd), run_by))
        return {**stored, "exit_code": outcome.exit_code, "output": outcome.output.rstrip("\n")}

    def agent_messages(self, agent_id, last=5):
        messages = self._sessions.session(agent_id).messages
        first = max(0, len(messages) - last)
        return [{"number": number, "text": text} for number, text in enumerate(messages, start=1)][first:]

    def agent_text(self, agent_id, number):
        return self._server.store(agent_text_evidence(self._sessions.session(agent_id), number, self._clock()))
