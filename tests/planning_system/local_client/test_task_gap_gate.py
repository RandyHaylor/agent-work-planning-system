"""Roadmap step 12: `task start` runs a worker only once the gap check of its task passed (or the admin overrode it);
gaps block the start with a message listing them."""
from __future__ import annotations

from pathlib import Path

import pytest

from planning_system.local_client.harness_adapters.fakes import FakeAiCliAdapter
from planning_system.local_client.task_runner import (RunningSessionsRegistry, TaskGapGate, TaskRunner,
                                                      TaskSessionLauncher, TaskStartRefused, TaskStartRequest)


class Clock:
    def __init__(self):
        self.now, self.slept = 0.0, []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def _gate(api, clock):
    return TaskGapGate(api, poll_seconds=5, clock=clock.time, sleep=clock.sleep)


def _request(node, role="worker", wait=600):
    return TaskStartRequest(node["id"], "worker-1", role, "tok", Path("/tmp/wt"), gap_check_wait_seconds=wait)


def test_a_passed_gap_check_lets_the_worker_start(api, server, task_node):
    clock = Clock()
    _gate(api, clock).check(_request(task_node))
    assert [r.path for r in server.requests] == [f"/nodes/{task_node['id']}/gap-check"]


def test_gaps_block_the_start_listing_them_the_review_and_the_override(api, server, task_node):
    server.seed_gap_check(task_node["id"], {"status": "failed", "gaps": ["where: no file path",
                                                                           "done: no test command"]})
    with pytest.raises(TaskStartRefused) as refused:
        _gate(api, Clock()).check(_request(task_node))
    message = str(refused.value)
    assert "where: no file path" in message and "done: no test command" in message
    assert f"rev-gap-{task_node['id']}" in message and "planning review override" in message


def test_the_gate_waits_for_a_pending_check_and_then_follows_its_verdict(api, server, task_node):
    server.seed_gap_check(task_node["id"], {"status": "pending"}, {"status": "taken"}, {"status": "overridden"})
    clock = Clock()
    _gate(api, clock).check(_request(task_node))
    assert clock.slept == [5, 5]


def test_a_check_still_pending_at_the_timeout_refuses_and_names_the_review_loop(api, server, task_node):
    server.seed_gap_check(task_node["id"], {"status": "pending"})
    with pytest.raises(TaskStartRefused) as refused:
        _gate(api, Clock()).check(_request(task_node, wait=12))
    assert "still pending" in str(refused.value) and "review serve" in str(refused.value)


def test_a_planner_session_is_not_gap_checked(api, server, task_node):
    _gate(api, Clock()).check(_request(task_node, role="planner"))
    assert server.requests == []


def test_the_task_runner_refuses_before_launching_anything(api, server, settings, task_node, tmp_path):
    server.seed_gap_check(task_node["id"], {"status": "failed", "gaps": ["what: no output named"]})
    adapter = FakeAiCliAdapter()
    runner = TaskRunner(TaskSessionLauncher(api, adapter, settings), RunningSessionsRegistry(tmp_path / "s.json"),
                        start_gate=_gate(api, Clock()))
    with pytest.raises(TaskStartRefused):
        runner.start_task(_request(task_node))
    assert adapter.sessions == [] and runner.running_tasks() == []
