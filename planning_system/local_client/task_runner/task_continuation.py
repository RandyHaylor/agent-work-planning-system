"""TaskContinuation: how a worker continues after its escalation is answered (roadmap step 12; user: "Resume, fallback
fresh"). A worker escalates with `planning supplementary create`: a requirement_request / tech_spike node the task
depends on. Once the planner has answered it (AGENT INTERPRETATION: the escalation node is `done`), the next
`task start` of that worker:
- resumes its earlier Claude session (the id recorded at its last start) with a message carrying the answer, when that
  session is not running, no older than the request's maximum age, and its transcript still exists;
- otherwise starts fresh: the normal start prompt plus the commits already on the task's branch and the answer.
With no answered escalation it changes nothing (a fresh start, build log #146)."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

from planning_system.api_client import PlanningApiClientInterface

from ..harness_adapters import AiCliAdapterInterface
from ..process_liveness import is_alive
from .types import TASK_ROLES, RunningSession, TaskStartRequest

WORKER_ROLE = TASK_ROLES[0]
ESCALATION_LABELS = frozenset({"requirement request", "tech spike"})   # the server's node labels
ANSWERED = "done"


@dataclass(frozen=True)
class Continuation:
    resume_session_id: Optional[str]   # resume this session with `message`; None = a fresh start
    message: str                       # resume: the whole message; fresh: a section for the start prompt


def branch_commits(directory: Path) -> list[str]:
    """One line per commit on the worktree's branch that main doesn't have (the last 30 when there is no main);
    [] outside a git repository."""
    for arguments in (["log", "--oneline", "main..HEAD"], ["log", "--oneline", "-n", "30"]):
        result = subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True, text=True)
        if result.returncode == 0:
            return [line for line in result.stdout.splitlines() if line.strip()]
    return []


class TaskContinuation:

    def __init__(self, api: PlanningApiClientInterface, adapter: AiCliAdapterInterface,
                 commits: Callable[[Path], list[str]] = branch_commits,
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self._api, self._adapter, self._commits, self._now = api, adapter, commits, now

    def plan(self, request: TaskStartRequest, previous: Optional[RunningSession],
             directory: Path) -> Optional[Continuation]:
        if request.role != WORKER_ROLE:
            return None
        answers = self._answered_escalations(request.node_id)
        if not answers:
            return None
        if self._resumable(request, previous):
            return Continuation(previous.harness_session_id, _resume_message(request.node_id, answers))
        branch = self._api.get_node(request.node_id).get("branch")
        return Continuation(None, _fresh_section(branch, self._commits(directory), answers))

    def _answered_escalations(self, node_id: int) -> list[str]:
        blocks = []
        for dependency in self._api.get_node(node_id).get("depends_on") or ():
            node = self._api.get_node(dependency)
            if ESCALATION_LABELS & set(node.get("labels") or ()) and node.get("state") == ANSWERED:
                blocks.append(self._answer_block(node))
        return blocks

    def _answer_block(self, node: dict) -> str:
        items = [item["text"] for item in self._api.content_list(node["id"]) if item.get("status", "open") == "open"]
        lines = [f"- {node['title']} (node {node['id']}): {node.get('goal_statement') or '(no goal statement)'}",
                 f"  {node.get('context_summary') or ''}".rstrip(),
                 *(f"  {text}" for text in items)]
        return "\n".join(line for line in lines if line.strip())

    def _resumable(self, request: TaskStartRequest, previous: Optional[RunningSession]) -> bool:
        if previous is None or previous.node_id != request.node_id or not previous.harness_session_id:
            return False
        if is_alive(previous.pid, previous.process_group) or not previous.started_at:
            return False
        age = self._now() - datetime.fromisoformat(previous.started_at)
        if age > timedelta(hours=request.resume_max_age_hours):
            return False
        return self._adapter.session_available(previous.harness_session_id)


def _resume_message(node_id: int, answers: list[str]) -> str:
    return (f"YOUR ESCALATION WAS ANSWERED (task {node_id}). The planner's answer:\n" + "\n".join(answers) +
            "\n\nContinue your task from where you stopped, with this answer. Everything in your earlier "
            "instructions still applies (the job, its rules, how to hand it over).")


def _fresh_section(branch: Optional[str], commits: list[str], answers: list[str]) -> str:
    listed = "\n".join(f"- {line}" for line in commits) or "- (none yet)"
    return ("EARLIER WORK ON THIS TASK\nAn earlier session worked on this task, raised an escalation and stopped; "
            "the escalation is now answered. Pick up from its work: it is in your workspace (check for uncommitted "
            f"files too). Commits already on {('branch ' + branch) if branch else 'this branch'}:\n{listed}\n"
            "The answer to the escalation:\n" + "\n".join(answers))
