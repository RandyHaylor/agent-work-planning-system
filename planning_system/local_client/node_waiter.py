"""NodeWaiter: `planning wait` (build log #81). Blocks until a node's worker session (started by this client) has
exited AND none of the node's reviews are pending or taken, or until the timeout; then reports what it found.
An interactive planner can't be woken when a worker finishes or reviews clear; a blocking wait it runs itself
replaces "I'll check again in 5 minutes" (which in the maze test never happened without a nudge)."""
from __future__ import annotations

import time
from typing import Callable

from planning_system.api_client import PlanningApiClientInterface

from .task_runner import TaskRunnerInterface

OPEN_REVIEW = ("pending", "taken")


class NodeWaiter:

    def __init__(self, api: PlanningApiClientInterface, task_runner: TaskRunnerInterface,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        self._api, self._task_runner, self._clock, self._sleep = api, task_runner, clock, sleep

    def wait(self, project_id: int, node_id: int, timeout_seconds: float = 540, poll_seconds: float = 5) -> dict:
        deadline = self._clock() + timeout_seconds
        while True:
            report = self._report(project_id, node_id)
            if report["settled"] or self._clock() >= deadline:
                return {**report, "timed_out": not report["settled"]}
            self._sleep(poll_seconds)

    def _report(self, project_id: int, node_id: int) -> dict:
        workers_running = [s.agent_id for s in self._task_runner.running_tasks()
                           if s.node_id == node_id and s.alive and getattr(s, "kind", "task") == "task"]
        reviews = self._api.list_reviews(project_id, node_id=node_id)
        open_reviews = [r["id"] for r in reviews if r["status"] in OPEN_REVIEW]
        failed = [{"id": r["id"], "target_kind": r.get("target_kind"), "reason": r.get("reason")}
                  for r in reviews if r["status"] == "failed"]
        return {"node_id": node_id, "workers_running": workers_running, "open_reviews": len(open_reviews),
                "failed_reviews": failed, "settled": not workers_running and not open_reviews}
