"""task_workspace: each worker task gets its own git worktree and scratch folder (roadmap step 10: "Workers share one
checkout and write outside the repo. They should get a worktree each.")."""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

import pytest

from planning_system.api_client import ClientSettings
from planning_system.local_client.harness_adapters.fakes import FakeAiCliAdapter
from planning_system.local_client.task_runner import TaskSessionLauncher, TaskStartRequest
from planning_system.local_client.task_runner.task_workspace import GitTaskWorkspaces, WorkspaceError


def _git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "work" / "repo"
    repo.mkdir(parents=True)
    _git("init", "-q", "-b", "main", cwd=repo)
    (repo / "a.txt").write_text("a\n")
    _git("add", "a.txt", cwd=repo)
    _git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "first", cwd=repo)
    return repo


def test_a_task_gets_its_own_worktree_on_its_branch_and_a_scratch_folder(repo):
    workspace = GitTaskWorkspaces().prepare(repo, 7, "task/7-build")
    assert workspace.directory == repo.parent / "worktrees" / "task-7"
    assert workspace.scratch == repo.parent / "scratch" / "task-7" and workspace.scratch.is_dir()
    assert _git("rev-parse", "--abbrev-ref", "HEAD", cwd=workspace.directory) == "task/7-build"
    assert _git("rev-parse", "--abbrev-ref", "HEAD", cwd=repo) == "main"          # the main checkout is untouched
    assert (workspace.directory / "a.txt").read_text() == "a\n"


def test_two_tasks_never_share_a_checkout_and_a_restart_reuses_its_worktree(repo):
    workspaces = GitTaskWorkspaces()
    first, second = workspaces.prepare(repo, 7, "task/7-a"), workspaces.prepare(repo, 8, "task/8-b")
    assert first.directory != second.directory
    (first.directory / "wip.txt").write_text("unsaved\n")
    again = workspaces.prepare(repo, 7, "task/7-a")
    assert again.directory == first.directory and (again.directory / "wip.txt").exists()


def test_an_existing_branch_is_checked_out_not_recreated(repo):
    _git("branch", "task/9-x", cwd=repo)
    workspace = GitTaskWorkspaces().prepare(repo, 9, "task/9-x")
    assert _git("rev-parse", "--abbrev-ref", "HEAD", cwd=workspace.directory) == "task/9-x"


def test_a_branch_checked_out_elsewhere_is_a_clear_error(repo):
    _git("switch", "-q", "-c", "task/5-y", cwd=repo)
    with pytest.raises(WorkspaceError, match="task/5-y"):
        GitTaskWorkspaces().prepare(repo, 5, "task/5-y")


def test_a_folder_that_is_not_a_git_repo_is_used_as_is(tmp_path):
    workspace = GitTaskWorkspaces().prepare(tmp_path, 3, "task/3-x")
    assert workspace.directory == tmp_path and workspace.scratch is None


class _Api:
    def __init__(self, branch):
        self.branch = branch

    def register_agent(self, agent_id, **metadata):
        self.registered = metadata

    def get_node(self, node_id):
        return {"id": node_id, "branch": self.branch}

    def brief(self, node_id, role):
        return {"text": f"brief for {role}"}

    def guidance(self, role, node_id=None):
        return {"text": f"{role} guidance"}


def _prompt(handle):
    deadline = time.monotonic() + 2
    while not handle.prompts and time.monotonic() < deadline:
        time.sleep(0.01)
    return handle.prompts[0]


def test_a_worker_session_runs_in_its_worktree_with_tmpdir_in_its_scratch_folder(repo):
    adapter = FakeAiCliAdapter()
    api = _Api("task/7-build")
    launcher = TaskSessionLauncher(api, adapter, ClientSettings("https://127.0.0.1:1", None, "planner-tok"))
    launcher.launch(TaskStartRequest(7, "w7", "worker", "wt", repo))
    handle = adapter.sessions[0]
    worktree, scratch = repo.parent / "worktrees" / "task-7", repo.parent / "scratch" / "task-7"
    assert handle.spec.working_directory == worktree
    assert handle.spec.environment["TMPDIR"] == str(scratch)
    assert api.registered["path"] == str(worktree)
    prompt = _prompt(handle)
    assert prompt.startswith("brief for worker\n\n") and prompt.endswith("worker guidance")
    assert str(worktree) in prompt and str(scratch) in prompt and "only" in prompt


def test_a_planner_session_stays_in_the_folder_it_was_given(repo):
    adapter = FakeAiCliAdapter()
    launcher = TaskSessionLauncher(_Api("task/1-x"), adapter, ClientSettings("https://127.0.0.1:1", None, "t"))
    launcher.launch(TaskStartRequest(1, "p1", "planner", "pt", repo))
    assert adapter.sessions[0].spec.working_directory == repo
    assert not (repo.parent / "worktrees").exists()
