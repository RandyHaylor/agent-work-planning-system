"""Roadmap step 12 (user: "Resume, fallback fresh"): when a worker's escalation is answered, `task start` resumes its
earlier Claude session with the answer; when that session is unavailable or too old, a fresh session starts from the
task node, the worktree and the commits."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from planning_system.local_client.harness_adapters.claude_code.ai_cli_adapter_claude_code import ClaudeCodeAdapter
from planning_system.local_client.harness_adapters.claude_code.headless_session_handle import (
    ClaudeCodeHeadlessSessionHandle)
from planning_system.local_client.harness_adapters.fakes import FakeAiCliAdapter
from planning_system.local_client.harness_adapters.types import HeadlessSessionSpec
from planning_system.local_client.task_runner import (RunningSession, RunningSessionsRegistry, TaskContinuation,
                                                      TaskRunner, TaskSessionLauncher, TaskStartRequest)

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
OLD_SESSION = "11111111-2222-3333-4444-555555555555"


class Commits:
    def __init__(self, lines=("abc123 add maze generator",)):
        self.lines = list(lines)

    def __call__(self, directory: Path) -> list[str]:
        return self.lines


def _runner(api, adapter, settings, tmp_path, commits=None):
    registry = RunningSessionsRegistry(tmp_path / "sessions.json")
    continuation = TaskContinuation(api, adapter, commits or Commits(), now=lambda: NOW)
    launcher = TaskSessionLauncher(api, adapter, settings, continuation=continuation)
    return TaskRunner(launcher, registry, now=lambda: NOW), registry


def _escalation(server, task, state="done"):
    escalation = server._new_node(task["parent_id"], "Which maze size?", "task", "Asked the planner.",
                                  ["requirement request"], None)
    escalation.update(state=state, goal_statement="The maze is 20 by 20 cells.")
    server.content.setdefault(escalation["id"], []).append(
        {"node_id": escalation["id"], "item": "G1", "reference_id": 99, "text": "The user chose 20 by 20.",
         "tags": [], "author": "planner-1"})
    task["depends_on"].append(escalation["id"])
    return escalation


def _previous(registry, task, started=NOW - timedelta(hours=1), alive=False):
    registry.record(RunningSession("worker-1", task["id"], "worker", "/tmp/wt", None, alive,
                                   harness_session_id=OLD_SESSION, started_at=started.isoformat()))


def _request(task, max_age=24.0):
    return TaskStartRequest(task["id"], "worker-1", "worker", "tok", Path("/tmp/wt"), resume_max_age_hours=max_age)


def _prompt(handle):
    import time
    deadline = time.monotonic() + 2
    while not handle.prompts and time.monotonic() < deadline:
        time.sleep(0.01)
    return handle.prompts[0]


def test_an_answered_escalation_resumes_the_earlier_session_with_the_answer(api, server, settings, task_node,
                                                                            tmp_path):
    adapter = FakeAiCliAdapter(available_sessions={OLD_SESSION})
    runner, registry = _runner(api, adapter, settings, tmp_path)
    _escalation(server, task_node)
    _previous(registry, task_node)
    session_id = runner.start_task(_request(task_node))
    handle = adapter.sessions[0]
    assert handle.spec.resume_session_id == OLD_SESSION and session_id == OLD_SESSION
    prompt = _prompt(handle)
    assert "The maze is 20 by 20 cells." in prompt and "The user chose 20 by 20." in prompt
    assert "Continue your task" in prompt and "brief for worker" not in prompt
    row = registry.get("worker-1")
    assert (row.harness_session_id, row.started_at) == (OLD_SESSION, NOW.isoformat())


def test_a_session_too_old_starts_fresh_from_the_node_the_worktree_and_the_commits(api, server, settings,
                                                                                    task_node, tmp_path):
    adapter = FakeAiCliAdapter(available_sessions={OLD_SESSION})
    runner, registry = _runner(api, adapter, settings, tmp_path)
    _escalation(server, task_node)
    _previous(registry, task_node, started=NOW - timedelta(hours=30))
    runner.start_task(_request(task_node))
    handle = adapter.sessions[0]
    assert handle.spec.resume_session_id is None
    prompt = _prompt(handle)
    assert prompt.startswith("brief for worker on Build the thing")
    assert "abc123 add maze generator" in prompt and "The maze is 20 by 20 cells." in prompt
    assert prompt.endswith(f"worker guidance for node {task_node['id']}")


def test_an_unavailable_session_starts_fresh(api, server, settings, task_node, tmp_path):
    adapter = FakeAiCliAdapter(available_sessions=set())
    runner, registry = _runner(api, adapter, settings, tmp_path)
    _escalation(server, task_node)
    _previous(registry, task_node)
    runner.start_task(_request(task_node))
    assert adapter.sessions[0].spec.resume_session_id is None
    assert "EARLIER WORK ON THIS TASK" in _prompt(adapter.sessions[0])


def test_no_answered_escalation_is_a_plain_fresh_start(api, server, settings, task_node, tmp_path):
    adapter = FakeAiCliAdapter(available_sessions={OLD_SESSION})
    runner, registry = _runner(api, adapter, settings, tmp_path)
    _escalation(server, task_node, state="open")
    _previous(registry, task_node)
    runner.start_task(_request(task_node))
    assert adapter.sessions[0].spec.resume_session_id is None
    assert _prompt(adapter.sessions[0]) == \
        f"brief for worker on Build the thing\n\nworker guidance for node {task_node['id']}"


def test_a_still_running_session_is_never_resumed(api, server, settings, task_node, tmp_path):
    import os
    adapter = FakeAiCliAdapter(available_sessions={OLD_SESSION})
    runner, registry = _runner(api, adapter, settings, tmp_path)
    _escalation(server, task_node)
    registry.record(RunningSession("worker-1", task_node["id"], "worker", "/tmp/wt", os.getpid(), True,
                                   process_group=False, harness_session_id=OLD_SESSION,
                                   started_at=NOW.isoformat()))
    runner.start_task(_request(task_node))
    assert adapter.sessions[0].spec.resume_session_id is None


def test_the_claude_handle_resumes_the_given_session(tmp_path):
    spec = HeadlessSessionSpec("worker-1", tmp_path, {}, resume_session_id=OLD_SESSION)
    command = ClaudeCodeHeadlessSessionHandle(spec, tmp_path)._build_command()
    assert command[command.index("--resume") + 1] == OLD_SESSION and "--session-id" not in command
    fresh = ClaudeCodeHeadlessSessionHandle(HeadlessSessionSpec("worker-1", tmp_path, {}), tmp_path)
    assert "--session-id" in fresh._build_command() and fresh.session_id != OLD_SESSION


def test_the_claude_adapter_finds_a_session_transcript_under_its_config_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    (tmp_path / "projects" / "-some-work-dir").mkdir(parents=True)
    (tmp_path / "projects" / "-some-work-dir" / f"{OLD_SESSION}.jsonl").write_text("{}\n")
    adapter = ClaudeCodeAdapter.__new__(ClaudeCodeAdapter)
    assert adapter.session_available(OLD_SESSION)
    assert not adapter.session_available("99999999-2222-3333-4444-555555555555")
