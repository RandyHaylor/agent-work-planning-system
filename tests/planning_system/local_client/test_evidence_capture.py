"""The local client captures evidence about our own work (roadmap step 11, build log #153). User: "We use system
captured evidence as a requirement"; "when something is cited it's added as a citation to the citation system not
just trusted that repo or agent comment will always be there". The client runs git / runs the command / reads the
agent's session log itself and sends a copy with the quote key; the agent never supplies the stored text."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from planning_system.contract import Invalid, NotFound
from planning_system.local_client.evidence_capture import (AgentSession, EvidenceCapture, SubprocessCommandExecutor,
                                                           SubprocessGit)
from planning_system.local_client.evidence_capture.fakes import (FakeAgentSessions, FakeCapturingAgent,
                                                                 RecordingEvidenceServer)
from planning_system.server.domain.references import CAPTURED_EVIDENCE_FIELDS

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
NOW = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "maze"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "task/7-maze")
    git(repo, "config", "user.name", "worker-7")
    git(repo, "config", "user.email", "worker-7@agents")
    (repo / "src").mkdir()
    (repo / "src" / "maze.js").write_text("".join(f"line {n}\n" for n in range(1, 11)))
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "Add maze generator\n\nBody text.")
    return repo


@pytest.fixture
def capture():
    server = RecordingEvidenceServer()
    sessions = FakeAgentSessions({"worker-7": AgentSession("worker-7", "worker", 7, (
        "I'll start with the generator.", "All 18 tests pass on my branch.\nCommitted as a1b2c3."))})
    service = EvidenceCapture(SubprocessGit(), SubprocessCommandExecutor(), sessions, server,
                              FakeCapturingAgent("planner-1"), clock=lambda: NOW)
    return service, server


def stored(server):
    evidence = server.stored[-1]
    assert set(evidence.metadata) == set(CAPTURED_EVIDENCE_FIELDS[evidence.origin])
    assert all(isinstance(v, str) for v in evidence.metadata.values())
    return evidence


def test_commit_is_captured_from_git_with_its_diff(capture, repo):
    service, server = capture
    result = service.commit("HEAD", str(repo))
    evidence = stored(server)
    assert evidence.origin == "commit" and evidence.owner == "planner-1"
    sha = git(repo, "rev-parse", "HEAD")
    assert evidence.metadata == {**evidence.metadata, "sha": sha, "branch": "task/7-maze",
                                 "message": "Add maze generator", "changed_files": "src/maze.js",
                                 "author_agent": "worker-7"}
    assert evidence.metadata["time"].startswith("20")
    assert sha in evidence.text and "+line 3" in evidence.text
    assert result["citation"].startswith("[ref-")


def test_a_file_is_captured_as_committed_with_its_lines_and_blob(capture, repo):
    service, server = capture
    (repo / "src" / "maze.js").write_text("uncommitted edit\n")          # the working copy is not what is stored
    service.repo_file("src/maze.js", "HEAD", "3-5", str(repo))
    evidence = stored(server)
    assert evidence.origin == "repo_file"
    assert evidence.text == "line 3\nline 4\nline 5"
    assert evidence.metadata["lines"] == "3-5" and evidence.metadata["path"] == "src/maze.js"
    assert evidence.metadata["commit"] == git(repo, "rev-parse", "HEAD")
    assert evidence.metadata["blob_hash"] == git(repo, "rev-parse", "HEAD:src/maze.js")
    assert evidence.metadata["repo"] == "maze"


def test_a_whole_file_and_a_bad_range(capture, repo):
    service, server = capture
    service.repo_file("src/maze.js", "HEAD", None, str(repo))
    assert stored(server).metadata["lines"] == "all" and stored(server).text.count("\n") == 9
    with pytest.raises(Invalid):
        service.repo_file("src/maze.js", "HEAD", "8-40", str(repo))


def test_a_command_run_is_captured_with_exit_code_commit_and_dirty_flag(capture, repo):
    service, server = capture
    argv = [sys.executable, "-c", "print('18 of 18 passing'); import sys; sys.exit(3)"]
    result = service.command_run(argv, str(repo))
    evidence = stored(server)
    assert evidence.origin == "command_run" and evidence.owner == "planner-1"
    assert evidence.text == "18 of 18 passing"
    meta = evidence.metadata
    assert (meta["exit_code"], meta["dirty"], meta["run_by"]) == ("3", "false", "planner-1")
    assert meta["commit"] == git(repo, "rev-parse", "HEAD") and meta["cwd"] == str(repo)
    assert "18 of 18 passing" in meta["command"] and meta["started_at"] <= meta["ended_at"]
    assert len(meta["output_sha256"]) == 64
    assert result["exit_code"] == 3 and result["output"] == "18 of 18 passing"
    (repo / "new.txt").write_text("x")
    service.command_run([sys.executable, "-c", "pass"], str(repo))
    assert stored(server).metadata["dirty"] == "true" and stored(server).text == "(no output)"


def test_a_command_outside_a_repo_has_no_commit(capture, tmp_path):
    service, server = capture
    service.command_run([sys.executable, "-c", "print('hi')"], str(tmp_path))
    assert stored(server).metadata["commit"] == ""


def test_agent_messages_are_listed_and_one_is_captured_word_for_word(capture):
    service, server = capture
    listed = service.agent_messages("worker-7", last=5)
    assert [m["number"] for m in listed] == [1, 2]
    service.agent_text("worker-7", 2)
    evidence = stored(server)
    assert evidence.origin == "agent_text" and evidence.owner == "worker-7"
    assert evidence.text == "All 18 tests pass on my branch.\nCommitted as a1b2c3."
    assert evidence.metadata == {"agent_id": "worker-7", "role": "worker", "node_id": "7",
                                 "time": "2026-12-01T10:00:00+00:00", "verbatim": "true"}
    with pytest.raises(Invalid):
        service.agent_text("worker-7", 3)
    with pytest.raises(NotFound):
        service.agent_messages("nobody")


def test_claude_code_session_log_yields_the_agents_text_messages(tmp_path):
    from planning_system.local_client.harness_adapters.claude_code import ClaudeCodeAdapter
    events = [{"type": "system", "subtype": "init"},
              {"type": "assistant", "message": {"content": [{"type": "text", "text": "First."}]}},
              {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {}}]}},
              {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
              {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done:\n18 pass."}]}},
              {"type": "result", "result": "Done:\n18 pass."}]
    (tmp_path / "worker-7.ndjson").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    adapter = ClaudeCodeAdapter(session_logs_directory=tmp_path)
    assert adapter.session_messages("worker-7") == ["First.", "Done:\n18 pass."]
    assert adapter.session_messages("nobody") == []
