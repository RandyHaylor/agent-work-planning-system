"""TaskGapGate: before `planning task start` runs a worker, the gap check of its task must have passed (roadmap step
12; user: "Yes, add a gap check"). Asks the server for the check of the task's current brief (the server opens one
when there is none), waits while a review loop decides it, and refuses the start while gaps are open. Passed or
overridden by the admin: the start goes ahead. A planner (dev manager) session is not gap checked."""
from __future__ import annotations

import time
from typing import Callable

from planning_system.api_client import PlanningApiClientInterface
from planning_system.errors import Conflict

from .types import TASK_ROLES, TaskStartRequest

WORKER_ROLE = TASK_ROLES[0]
GO = frozenset({"passed", "overridden"})
WAITING = frozenset({"pending", "taken"})
DEFAULT_POLL_SECONDS = 5.0


class TaskStartRefused(Conflict):
    """The task can't start yet: its gap check found gaps, or is still undecided."""


class TaskGapGate:

    def __init__(self, api: PlanningApiClientInterface, poll_seconds: float = DEFAULT_POLL_SECONDS,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        self._api, self._poll, self._clock, self._sleep = api, poll_seconds, clock, sleep

    def check(self, request: TaskStartRequest) -> None:
        """Returns when the worker may start; raises TaskStartRefused otherwise."""
        if request.role != WORKER_ROLE:
            return
        deadline = self._clock() + request.gap_check_wait_seconds
        while True:
            check = self._api.gap_check(request.node_id)
            if check["status"] in GO:
                return
            if check["status"] not in WAITING:
                raise TaskStartRefused(_gaps_message(request.node_id, check))
            if self._clock() >= deadline:
                raise TaskStartRefused(
                    f"task {request.node_id} can't start: its gap check {check['review_id']} is still pending after "
                    f"{request.gap_check_wait_seconds:g}s. A review loop must be running for the project "
                    "(`planning review serve --project P`); run task start again once it has decided.")
            self._sleep(self._poll)


def _gaps_message(node_id: int, check: dict) -> str:
    gaps = check.get("gaps") or [check.get("reason") or "(no gap named)"]
    listed = "\n".join(f"- {gap}" for gap in gaps)
    return (f"task {node_id} can't start: the gap check {check['review_id']} found what a worker would have to ask "
            f"or guess:\n{listed}\nFill them on the node (planning nodes update / planning content add), then run "
            f"task start again (a changed node gets a new check). The admin can override: planning review override "
            f"{check['review_id']} --note \"why\".")
