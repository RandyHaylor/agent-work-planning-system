"""task_session_launcher: TaskStartRequest -> start prompt (the node's brief via api_client) -> adapter session."""
from __future__ import annotations

import threading
import time
from typing import Optional

from planning_system.api_client import ClientSettings, PlanningApiClientInterface
from planning_system.api_client.types import ENV_CA_CERT, ENV_TOKEN, ENV_URL

from ..harness_adapters import AiCliAdapterInterface, HeadlessSessionSpec, PersistentReviewerSessionHandle
from .task_continuation import TaskContinuation
from .task_workspace import GitTaskWorkspaces, TaskWorkspace, workspace_instructions
from .types import TASK_ROLES, RunningSession, TaskStartRequest

WORKER_ROLE = TASK_ROLES[0]

PROMPT_HANDOFF_WAIT_SECONDS = 10.0


class TaskSessionLauncher:

    def __init__(self, api: PlanningApiClientInterface, adapter: AiCliAdapterInterface,
                 settings: ClientSettings, workspaces: Optional[GitTaskWorkspaces] = None,
                 continuation: Optional[TaskContinuation] = None):
        """continuation: how a worker continues once its escalation is answered (roadmap step 12)."""
        self._api = api
        self._adapter = adapter
        self._settings = settings
        self._workspaces = workspaces or GitTaskWorkspaces()
        self._continuation = continuation

    def launch(self, request: TaskStartRequest,
               previous: Optional[RunningSession] = None) -> PersistentReviewerSessionHandle:
        """Registers the agent, spawns the session and sends the start prompt in the background; returns once
        the prompt has been handed over (not when the session finishes). A worker runs in its own worktree of
        the repo given as its folder (roadmap step 10). previous: this agent's last recorded start; a worker whose
        escalation is answered resumes it, or starts fresh with its earlier work (roadmap step 12)."""
        workspace = self._workspace(request)
        self._api.register_agent(request.agent_id, path=str(workspace.directory))
        continuation = self._continuation.plan(request, previous, workspace.directory) \
            if self._continuation is not None else None
        resume_id = continuation.resume_session_id if continuation is not None else None
        prompt = continuation.message if resume_id else self._start_prompt(
            request, workspace, continuation.message if continuation is not None else "")
        handle = self._adapter.spawn_headless_session(HeadlessSessionSpec(
            request.agent_id, workspace.directory, self._session_environment(request, workspace),
            request.allowed_tools, model=request.model, resume_session_id=resume_id))
        threading.Thread(target=handle.send_prompt_and_await_response, args=(prompt,), daemon=True).start()
        self._wait_for_prompt_handoff(handle)
        return handle

    def _workspace(self, request: TaskStartRequest) -> TaskWorkspace:
        if request.role != WORKER_ROLE:
            return TaskWorkspace(request.working_directory)
        branch = self._api.get_node(request.node_id).get("branch")
        return self._workspaces.prepare(request.working_directory, request.node_id, branch)

    def _start_prompt(self, request: TaskStartRequest, workspace: TaskWorkspace, earlier_work: str = "") -> str:
        """The server's short brief first, then (a worker in its worktree) where it may write, then (a fresh start
        after an answered escalation) the earlier work and the answer, then the role's preset-composed guidance
        (build log #72), composed from the node's preset (build log #171); no JSON."""
        brief = self._api.brief(request.node_id, request.role)["text"]
        middle = f"{workspace_instructions(workspace)}\n\n" if workspace.scratch else ""
        earlier = f"{earlier_work}\n\n" if earlier_work else ""
        guidance = self._api.guidance(request.role, request.node_id)["text"]
        return f"{brief}\n\n{middle}{earlier}{guidance}"

    def _session_environment(self, request: TaskStartRequest, workspace: TaskWorkspace) -> dict[str, str]:
        """The task token goes only here, never into the prompt."""
        scratch = {"TMPDIR": str(workspace.scratch)} if workspace.scratch else {}
        return {ENV_URL: self._settings.base_url, ENV_TOKEN: request.token,
                ENV_CA_CERT: str(self._settings.ca_cert_path or ""), **scratch}

    @staticmethod
    def _wait_for_prompt_handoff(handle: PersistentReviewerSessionHandle) -> None:
        """Handles that run a real process expose `pid` once the prompt is written; wait for it so the caller
        (often a short-lived `planning` command) does not exit first. Other handles return at once."""
        if not hasattr(handle, "pid"):
            return
        deadline = time.monotonic() + PROMPT_HANDOFF_WAIT_SECONDS
        while handle.pid is None and time.monotonic() < deadline:
            time.sleep(0.05)
