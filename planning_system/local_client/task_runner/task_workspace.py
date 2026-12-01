"""task_workspace: a worker task's own git worktree and scratch folder (roadmap step 10: "Workers share one checkout
and write outside the repo. They should get a worktree each.").

Layout beside the project's repo (RUNNING.md: the repo is <work dir>/repo):
  <work dir>/worktrees/task-<node id>   a `git worktree` of the repo on the task's branch
  <work dir>/scratch/task-<node id>     the task's scratch folder (the session's TMPDIR)
A restart of the same task reuses both. A folder that is not a git repository is used as it is."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


class WorkspaceError(RuntimeError):
    """The worktree could not be made (e.g. the branch is checked out in another worktree)."""


@dataclass(frozen=True)
class TaskWorkspace:
    directory: Path                  # where the session runs and writes
    scratch: Optional[Path] = None   # its scratch folder; None when the folder given is used as it is


class GitTaskWorkspaces:

    def prepare(self, repo: Path, node_id: int, branch: Optional[str]) -> TaskWorkspace:
        repo = Path(repo)
        if not branch or not (repo / ".git").exists():
            return TaskWorkspace(repo)
        directory = repo.parent / "worktrees" / f"task-{node_id}"
        scratch = repo.parent / "scratch" / f"task-{node_id}"
        scratch.mkdir(parents=True, exist_ok=True)
        if not directory.exists():
            self._add_worktree(repo, directory, branch)
        return TaskWorkspace(directory, scratch)

    def _add_worktree(self, repo: Path, directory: Path, branch: str) -> None:
        exists = self._git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False).returncode == 0
        arguments = ["worktree", "add", str(directory), branch] if exists \
            else ["worktree", "add", "-b", branch, str(directory)]
        result = self._git(repo, *arguments, check=False)
        if result.returncode != 0:
            raise WorkspaceError(f"could not make a worktree for branch {branch} at {directory}: "
                                 f"{result.stderr.strip()} (a branch can be checked out in one place only; "
                                 f"switch {repo} back to main)")

    @staticmethod
    def _git(repo: Path, *arguments: str, check: bool) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(repo), *arguments], capture_output=True, text=True, check=check)


def workspace_instructions(workspace: TaskWorkspace) -> str:
    """The start prompt's last part for a worker in its own worktree."""
    return (f"YOUR WORKSPACE\n- {workspace.directory} is your own git worktree, already on your task's branch. "
            f"Work and commit there; never switch branches, never touch the main checkout or other worktrees.\n"
            f"- Write files only inside {workspace.directory}, or for scratch output (logs, test runs, helper "
            f"scripts) inside {workspace.scratch} (also $TMPDIR). Nothing anywhere else.")
