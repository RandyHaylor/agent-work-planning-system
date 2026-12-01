"""TaskRunner facade: launcher + registry."""
from __future__ import annotations

import os
import signal
from dataclasses import replace
from datetime import datetime, timezone
from typing import Callable, Optional

from ..harness_adapters import PersistentReviewerSessionHandle
from ..process_liveness import is_alive
from .interface import RunningSessionsRegistryInterface, TaskRunnerInterface
from .task_gap_gate import TaskGapGate
from .task_session_launcher import TaskSessionLauncher
from .types import RunningSession, TaskStartRequest


class TaskRunner(TaskRunnerInterface):

    def __init__(self, launcher: TaskSessionLauncher, registry: RunningSessionsRegistryInterface,
                 launch_guard: Optional[Callable[[], None]] = None, start_gate: Optional[TaskGapGate] = None,
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        """launch_guard: raises to refuse a start (a halted client, build log #68); start_gate: the task's gap check
        (roadmap step 12), raises TaskStartRefused while it has gaps."""
        self._launcher = launcher
        self._registry = registry
        self._launch_guard = launch_guard or (lambda: None)
        self._start_gate = start_gate
        self._now = now
        self._handles: dict[str, PersistentReviewerSessionHandle] = {}

    def start_task(self, request: TaskStartRequest) -> str:
        self._launch_guard()
        if self._start_gate is not None:
            self._start_gate.check(request)
        previous = next((s for s in self._registry.all() if s.agent_id == request.agent_id), None)
        handle = self._launcher.launch(request, previous)
        self._handles[request.agent_id] = handle
        self._registry.record(RunningSession(request.agent_id, request.node_id, request.role,
                                             str(request.working_directory), getattr(handle, "pid", None),
                                             harness_session_id=handle.session_id,
                                             started_at=self._now().isoformat()))
        return handle.session_id

    def stop_task(self, agent_id: str) -> None:
        """Terminates by handle when this process started it, otherwise by the recorded pid (a later
        `planning task stop` runs in a new process). Never calls the server."""
        handle = self._handles.pop(agent_id, None)
        if handle is not None:
            handle.terminate()
        else:
            self._kill_recorded_process(agent_id)
        self._registry.mark_stopped(agent_id)

    def running_tasks(self) -> list[RunningSession]:
        """Each session's `alive` is checked against the real process (build log #76: a worker that died at once
        stayed `alive: true` in the registry); a session marked stopped stays not alive."""
        return [replace(s, alive=s.alive and is_alive(s.pid, s.process_group)) if s.pid is not None else s
                for s in self._registry.all()]

    def _kill_recorded_process(self, agent_id: str) -> None:
        pid = next((s.pid for s in self._registry.all() if s.agent_id == agent_id), None)
        if pid is None:
            return
        try:
            os.killpg(pid, signal.SIGTERM)    # headless sessions run in their own process group
        except (ProcessLookupError, PermissionError):
            pass
        except (OSError, AttributeError):
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
