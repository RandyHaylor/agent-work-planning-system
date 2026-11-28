"""NodeWaiter (`planning wait`, build log #81): returns once the node's worker has exited and its reviews are decided,
or on timeout; reports failed reviews so the planner knows what to fix."""
from __future__ import annotations

from dataclasses import dataclass

from planning_system.local_client.node_waiter import NodeWaiter


@dataclass
class Session:
    agent_id: str
    node_id: int
    alive: bool
    kind: str = "task"


class Runner:
    def __init__(self, sessions):
        self.sessions = sessions

    def running_tasks(self):
        return list(self.sessions)


class Api:
    def __init__(self, batches):
        self.batches, self.calls = list(batches), []

    def list_reviews(self, project_id, status=None, node_id=None):
        self.calls.append((project_id, node_id))
        return self.batches.pop(0) if len(self.batches) > 1 else self.batches[0]


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_returns_when_worker_exited_and_reviews_decided():
    clock = Clock()
    runner = Runner([Session("w1", 7, True)])
    api = Api([[{"id": "r1", "status": "pending"}],
               [{"id": "r1", "status": "taken"}],
               [{"id": "r1", "status": "failed", "target_kind": "content", "reason": "uncited"}]])

    def sleep(seconds):
        clock.sleep(seconds)
        runner.sessions[0].alive = False                 # the worker exits while we wait

    report = NodeWaiter(api, runner, clock, sleep).wait(1, 7, timeout_seconds=100, poll_seconds=5)
    assert report["settled"] and not report["timed_out"]
    assert report["failed_reviews"] == [{"id": "r1", "target_kind": "content", "reason": "uncited"}]
    assert api.calls[0] == (1, 7)


def test_times_out_with_what_is_still_open():
    clock = Clock()
    report = NodeWaiter(Api([[{"id": "r1", "status": "pending"}]]), Runner([]), clock, clock.sleep).wait(
        1, 7, timeout_seconds=12, poll_seconds=5)
    assert report["timed_out"] and report["open_reviews"] == 1 and not report["workers_running"]


def test_other_nodes_and_review_loops_do_not_count():
    clock = Clock()
    runner = Runner([Session("w9", 9, True), Session("loop", 7, True, kind="review_loop")])
    report = NodeWaiter(Api([[]]), runner, clock, clock.sleep).wait(1, 7, timeout_seconds=10)
    assert report["settled"] and report["workers_running"] == []
