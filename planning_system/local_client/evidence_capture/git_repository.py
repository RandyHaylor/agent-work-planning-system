"""SubprocessGit: GitPort over the `git` command line (any repository, any language)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from planning_system.errors import Invalid, NotFound

from .ports import GitPort
from .types import CommitFacts, FileFacts, TreeState

FIELD = "\x1f"


class SubprocessGit(GitPort):

    def commit(self, repo: str, rev: str) -> CommitFacts:
        sha = self._git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}")
        author, time, subject = self._git(repo, "show", "-s", f"--format=%an{FIELD}%cI{FIELD}%s", sha).split(FIELD, 2)
        changed = tuple(name for name in self._git(repo, "show", "--format=", "--name-only", sha).splitlines()
                        if name)
        shown = self._git(repo, "show", "--no-color", "--stat", "--patch", "--format=fuller", sha)
        return CommitFacts(sha, self._branch_of(repo, sha), subject, changed, author, time, shown)

    def file_at(self, repo: str, rev: str, path: str) -> FileFacts:
        sha = self._git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}")
        relative = self._relative_to_top(repo, path)
        blob = self._git(repo, "rev-parse", "--verify", f"{sha}:{relative}", missing=f"{path} is not in {rev}")
        text = self._git(repo, "cat-file", "blob", blob, strip=False)
        return FileFacts(Path(self._top(repo)).name, sha, relative, blob, text)

    def tree_state(self, cwd: str) -> TreeState:
        if self._run(cwd, "rev-parse", "--is-inside-work-tree").returncode != 0:
            return TreeState("", False)
        head = self._run(cwd, "rev-parse", "HEAD")
        status = self._git(cwd, "status", "--porcelain")
        return TreeState(head.stdout.strip() if head.returncode == 0 else "", bool(status))

    def _branch_of(self, repo: str, sha: str) -> str:
        """The current branch when it holds the commit, else the first local branch that does."""
        current = self._run(repo, "branch", "--show-current").stdout.strip()
        if current and self._run(repo, "merge-base", "--is-ancestor", sha, "HEAD").returncode == 0:
            return current
        holders = self._run(repo, "branch", "--contains", sha, "--format=%(refname:short)").stdout.split()
        return holders[0] if holders else ""

    def _top(self, repo: str) -> str:
        return self._git(repo, "rev-parse", "--show-toplevel")

    def _relative_to_top(self, repo: str, path: str) -> str:
        absolute = (Path(repo) / path).resolve()
        try:
            return absolute.relative_to(Path(self._top(repo)).resolve()).as_posix()
        except ValueError:
            raise Invalid(f"{path} is outside the repository {self._top(repo)}") from None

    def _git(self, repo: str, *args: str, missing: str = "", strip: bool = True) -> str:
        result = self._run(repo, *args)
        if result.returncode != 0:
            raise (NotFound if missing else Invalid)(missing or f"git {' '.join(args)}: {result.stderr.strip()}")
        return result.stdout.strip() if strip else result.stdout

    @staticmethod
    def _run(repo: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
