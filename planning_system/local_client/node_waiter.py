"""NodeWaiter: `planning wait` (build log #81). Blocks until a node's worker session (started by this client) has
exited AND none of the node's reviews are pending or taken, or until the timeout; then reports what it found.
An interactive planner can't be woken when a worker finishes or reviews clear; a blocking wait it runs itself
replaces "I'll check again in 5 minutes" (which in the maze test never happened without a nudge).

One wait is bounded by the planner's tool call (Claude Code's Bash tool allows at most 10 minutes), so the default
stays under it and a wait that times out reports its progress (reviews decided during the wait, still pending, taken)
and says to run it again (build log #147; maze run 2: a big node's reviews outran one wait)."""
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
        started = self._clock()
        deadline = started + timeout_seconds
        open_at_start = None
        while True:
            reviews = self._api.list_reviews(project_id, node_id=node_id)
            open_now = {r["id"] for r in reviews if r["status"] in OPEN_REVIEW}
            open_at_start = open_now if open_at_start is None else open_at_start
            report = self._report(node_id, reviews)
            if report["settled"] or self._clock() >= deadline:
                break
            self._sleep(poll_seconds)
        report["timed_out"] = not report["settled"]
        report["progress"] = {"decided_during_wait": len(open_at_start - open_now),
                              "pending": sum(r["status"] == "pending" for r in reviews),
                              "taken": sum(r["status"] == "taken" for r in reviews),
                              "waited_seconds": round(self._clock() - started)}
        if report["timed_out"]:
            report["next"] = (f"not settled yet: run `planning wait --project {project_id} --node {node_id}` again "
                              "(reviews are still being worked through; the counts above show how far they got)")
        return report

    def _report(self, node_id: int, reviews: list) -> dict:
        workers_running = [s.agent_id for s in self._task_runner.running_tasks()
                           if s.node_id == node_id and s.alive and getattr(s, "kind", "task") == "task"]
        open_reviews = [r["id"] for r in reviews if r["status"] in OPEN_REVIEW]
        failed = [{"id": r["id"], "target_kind": r.get("target_kind"), "reason": r.get("reason")}
                  for r in reviews if r["status"] == "failed"]
        return {"node_id": node_id, "workers_running": workers_running, "open_reviews": len(open_reviews),
                "failed_reviews": failed, "settled": not workers_running and not open_reviews}
