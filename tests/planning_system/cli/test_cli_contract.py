"""cli contract (planning/05-spec-cli.md tests 1-6), on [fake, real]; api_client and local_client are recording fakes."""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest

import planning_system.cli as cli_package
from planning_system.api_client import ApiError, ClientSettings
from planning_system.api_client.fakes import RecordingPlanningApiClient
from planning_system.cli import CliDependencies, PlanningCommandLine
from planning_system.cli.fakes import FakeCommandLine
from planning_system.contract import Forbidden, Invalid, NotFound
from planning_system.local_client.fakes import RecordingLocalClient
from planning_system.local_client.task_runner import TaskStartRequest

ENV = {"PLANNING_TOKEN": "tok", "PLANNING_URL": "https://127.0.0.1:8443"}


class _FakeLogin:
    def login(self):
        return "admin-tok"


class Harness:
    def __init__(self, command_line_class, api_error=None):
        self.api = RecordingPlanningApiClient(raise_error=api_error, responses={"me": {"scope_node_id": 42}})
        self.local = RecordingLocalClient()
        self.editor_launches = 0
        self.command_line = command_line_class(CliDependencies(
            api_factory=lambda settings: self.api,
            local_client_factory=lambda settings: self.local,
            admin_login_factory=lambda api: _FakeLogin(),
            settings_from_environment=lambda env: ClientSettings(env.get("PLANNING_URL", "https://127.0.0.1:8443"),
                                                                 None, env.get("PLANNING_TOKEN")),
            launch_guidance_editor=self._launch))

    def _launch(self):
        self.editor_launches += 1

    def run(self, *argv, env=ENV):
        self.out, self.err = io.StringIO(), io.StringIO()
        return self.command_line.run(list(argv), env, self.out, self.err)


@pytest.fixture(params=[pytest.param(FakeCommandLine, id="fake"),
                        pytest.param(PlanningCommandLine, id="real")])
def command_line_class(request):
    return request.param


@pytest.fixture
def harness(command_line_class):
    return Harness(command_line_class)


SERVER_COMMANDS = [
    (["admin", "logout"], "end_admin_session", {}),
    (["me"], "me", {}),
    (["credentials", "mint", "--role", "worker", "--project", "1", "--scope", "5", "--agent", "a1"],
     "mint_credential", {"role": "worker", "project_id": 1, "scope_node_id": 5, "agent_id": "a1"}),
    (["credentials", "quote-key", "--label", "laptop"], "mint_quote_key", {"install_label": "laptop"}),
    (["credentials", "revoke", "cred-7"], "revoke_credential", {"credential_id": "cred-7"}),
    (["credentials", "rotate", "cred-7"], "rotate_credential", {"credential_id": "cred-7"}),
    (["agents", "register", "a1", "--host", "h", "--model", "m"], "register_agent",
     {"agent_id": "a1", "host": "h", "model": "m"}),
    (["projects", "create", "--title", "T", "--summary", "S"], "create_project",
     {"title": "T", "context_summary": "S"}),
    (["nodes", "create", "--parent", "1", "--title", "N", "--level", "task", "--summary", "S", "--labels", "a", "b",
      "--depends-on", "2", "3", "--position", "0"], "create_node",
     {"parent_id": 1, "title": "N", "level_label": "task", "context_summary": "S", "labels": ["a", "b"],
      "depends_on": [2, 3], "position": 0, "goal_statement": ""}),
    (["nodes", "create", "--parent", "1", "--title", "N", "--level", "task", "--summary", "S", "--goal", "N does X."],
     "create_node", {"parent_id": 1, "title": "N", "level_label": "task", "context_summary": "S",
                     "goal_statement": "N does X."}),
    (["nodes", "update", "3", "--goal", "It does Y."], "update_node", {"node_id": 3, "goal_statement": "It does Y."}),
    (["nodes", "submit", "3"], "submit_node", {"node_id": 3}),
    (["nodes", "list", "--project", "1", "--state", "open"], "nodes_by_state", {"project_id": 1, "state": "open"}),
    (["nodes", "get", "3"], "get_node", {"node_id": 3}),
    (["nodes", "children", "3"], "children", {"node_id": 3}),
    (["nodes", "ancestors", "3"], "ancestors", {"node_id": 3}),
    (["nodes", "ready", "3"], "ready_children", {"node_id": 3}),
    (["nodes", "update", "3", "--title", "New"], "update_node", {"node_id": 3, "title": "New"}),
    (["nodes", "move", "3", "--parent", "1", "--position", "2"], "move_node",
     {"node_id": 3, "new_parent_id": 1, "position": 2}),
    (["nodes", "state", "3", "done"], "set_state", {"node_id": 3, "state": "done"}),
    (["nodes", "context", "3"], "context", {"node_id": 3}),
    (["brief", "3"], "brief", {"node_id": 3, "role": "worker"}),
    (["brief", "3", "--role", "planner"], "brief", {"node_id": 3, "role": "planner"}),
    (["content", "add", "3", "--text", "hello", "--tags", "verdict"], "add_content",
     {"node_id": 3, "text": "hello", "tags": ["verdict"]}),
    (["content", "replace", "3", "Sn9", "--text", "v2"], "replace_content",
     {"node_id": 3, "item": "Sn9", "text": "v2"}),
    (["content", "list", "3"], "content_list", {"node_id": 3}),
    (["content", "resolve", "3", "Sn9", "--note", "answered [q:2-2]"], "resolve_content",
     {"node_id": 3, "item": "Sn9", "note": "answered [q:2-2]", "tags": []}),
    (["content", "withdraw", "3", "Sn9", "--note", "not needed"], "withdraw_content",
     {"node_id": 3, "item": "Sn9", "note": "not needed", "tags": []}),
    # GSN elements and the project's argument (build log #124)
    (["content", "add", "3", "--type", "Solution", "--text", "the user asked", "--refs", "[q:2-2]",
      "--under", "G1"], "add_content",
     {"node_id": 3, "gsn_type": "Solution", "text": "the user asked", "references": ["[q:2-2]"], "under": "G1"}),
    (["content", "replace", "3", "Sn9", "--text", "v2", "--type", "Context"], "replace_content",
     {"node_id": 3, "item": "Sn9", "text": "v2", "gsn_type": "Context"}),
    (["content", "withdraw", "3", "Sn9", "--note", "dropped", "--type", "Justification"], "withdraw_content",
     {"node_id": 3, "item": "Sn9", "note": "dropped", "tags": [], "gsn_type": "Justification"}),
    (["argument", "show", "--project", "1"], "argument_show", {"project_id": 1}),
    (["argument", "link", "--project", "1", "S1", "N5", "--as", "SupportedBy"], "argument_link",
     {"project_id": 1, "source": "S1", "target": "N5", "relationship": "SupportedBy"}),
    (["argument", "unlink", "--project", "1", "N6", "G1", "--as", "Challenges"], "argument_unlink",
     {"project_id": 1, "source": "N6", "target": "G1", "relationship": "Challenges"}),
    (["task", "assign", "3", "--agent", "a1", "--branch", "feat/x"], "assign",
     {"node_id": 3, "agent_id": "a1", "branch": "feat/x"}),
    (["task", "assign", "3", "--agent", "a1"], "assign", {"node_id": 3, "agent_id": "a1"}),   # default branch
    (["toc", "c1"], "reader_toc", {"reader_id": "c1"}),
    (["get", "c1", "--section", "2"], "reader_get", {"reader_id": "c1", "section": "2"}),
    (["search", "foo", "--ids", "c1", "c2"], "reader_search", {"terms": "foo", "ids": ["c1", "c2"]}),
    (["json", "c1", "--keys", "--depth", "2"], "reader_json", {"reader_id": "c1", "flags": ["--keys", "--depth", "2"]}),
    (["lines", "c1", "1", "5"], "reader_lines", {"reader_id": "c1", "start": 1, "end": 5}),
    (["cite", "c1", "1", "5"], "reader_cite", {"reader_id": "c1", "start_line": 1, "end_line": 5}),
    (["references", "get", "ref-4"], "get_reference", {"reference_id": "ref-4"}),
    (["references", "lines", "ref-4", "--start", "1", "--end", "3"], "reference_lines",
     {"reference_id": "ref-4", "start": 1, "end": 3}),
    (["references", "render", "[c1:1-5]"], "render_citation", {"citation": "[c1:1-5]"}),
    (["guidance", "worker"], "guidance", {"role": "worker"}),
    (["guidance", "planner"], "guidance", {"role": "planner"}),
    (["guidance", "templates"], "guidance_templates", {}),
    (["guidance", "rules"], "guidance_rules", {}),
    (["review", "list", "--project", "1", "--status", "failed", "--node", "3"], "list_reviews",
     {"project_id": 1, "status": "failed", "node_id": 3}),
    (["review", "list", "--project", "1"], "list_reviews", {"project_id": 1}),
    (["review", "show", "rev-9"], "get_review", {"review_id": "rev-9"}),
    (["admin", "halt"], "halt_server", {"reason": ""}),
    (["admin", "halt", "--project", "4", "--reason", "maze"], "halt_server", {"project_id": 4, "reason": "maze"}),
    (["admin", "unhalt", "--project", "4"], "unhalt_server", {"project_id": 4}),
    (["admin", "unhalt"], "unhalt_server", {}),
    (["admin", "halt-status"], "halt_status", {}),
]


def _sent(api, name):
    return [(n, {k: v for k, v in a.items()}) for n, a in api.calls if n == name]


@pytest.mark.parametrize("argv, method, expected", SERVER_COMMANDS, ids=lambda v: " ".join(v) if isinstance(v, list) else None)
def test_1_each_server_command_calls_one_api_method_and_prints_json(harness, argv, method, expected):
    assert harness.run(*argv) == 0
    assert len(harness.api.calls) == 1
    name, arguments = harness.api.calls[0]
    assert name == method
    assert {k: v for k, v in arguments.items() if v not in (None, (), [])} == \
        {k: v for k, v in expected.items() if v not in (None, (), [])}
    assert json.loads(harness.out.getvalue()) == harness.api.responses.get(method, {"called": method})
    assert harness.local.calls == []


def test_1_supplementary_targets_own_task_from_me(harness):
    assert harness.run("supplementary", "create", "--kind", "tech_spike", "--title", "S", "--summary", "x") == 0
    assert harness.api.calls[-1] == ("create_supplementary_task",
                                     {"node_id": 42, "kind": "tech_spike", "title": "S", "context_summary": "x",
                                      "goal_statement": "", "challenges": None})
    assert harness.run("supplementary", "create", "--kind", "requirement_request", "--title", "D", "--summary", "x",
                       "--goal", "G1 is wrong.", "--challenges", "G1") == 0
    assert harness.api.calls[-1][1]["challenges"] == "G1"


@pytest.mark.parametrize("argv, method, arguments", [
    (["kb", "create", "--title", "Maze", "--summary", "s"], "create_knowledge_base", {"title": "Maze", "summary": "s"}),
    (["kb", "expose", "3", "--project", "1"], "set_knowledge_base_exposure",
     {"kb_id": 3, "project_id": 1, "exposed": True}),
    (["kb", "unexpose", "3", "--project", "1"], "set_knowledge_base_exposure",
     {"kb_id": 3, "project_id": 1, "exposed": False}),
    (["kb", "default", "3", "--project", "1"], "set_knowledge_base_worker_default",
     {"kb_id": 3, "project_id": 1, "on": True}),
    (["kb", "undefault", "3", "--project", "1"], "set_knowledge_base_worker_default",
     {"kb_id": 3, "project_id": 1, "on": False}),
    (["kb", "whitelist", "5", "--kbs", "3", "4"], "set_node_knowledge_base_whitelist",
     {"node_id": 5, "kb_ids": [3, 4]}),
    (["kb", "unwhitelist", "5"], "set_node_knowledge_base_whitelist", {"node_id": 5, "kb_ids": []}),
    (["kb", "node", "5"], "node_knowledge_base_whitelist", {"node_id": 5}),
    (["kb", "toc", "3"], "knowledge_base_toc", {"kb_id": 3}),
    (["kb", "read", "3", "4"], "knowledge_base_page", {"kb_id": 3, "page_id": 4}),
    (["kb", "search", "3", "blue walls"], "search_knowledge_base", {"kb_id": 3, "terms": "blue walls"}),
    (["kb", "write", "3", "--title", "W", "--summary", "s", "--text", "x", "--parent", "2"],
     "write_knowledge_base_page", {"kb_id": 3, "title": "W", "summary": "s", "text": "x", "parent_id": 2}),
    (["kb", "propose", "3", "--node", "5", "--title", "W", "--summary", "s", "--text", "x"],
     "propose_knowledge_base_entry", {"kb_id": 3, "node_id": 5, "title": "W", "summary": "s", "text": "x"}),
    (["kb", "proposals", "--project", "1"], "knowledge_base_proposals", {"project_id": 1}),
    (["kb", "merge", "5", "2", "--page", "4"], "merge_knowledge_base_proposal", {"node_id": 5, "item": "2",
                                                                               "page_id": 4}),
    (["kb", "reject", "5", "2", "--note", "n"], "reject_knowledge_base_proposal", {"node_id": 5, "item": "2",
                                                                                 "note": "n"}),
])
def test_kb_commands_make_one_call_each(harness, argv, method, arguments):
    """Roadmap step 12: knowledge bases."""
    assert harness.run(*argv) == 0
    name, sent = harness.api.calls[-1]
    assert name == method
    assert {k: v for k, v in sent.items() if v is not None} == arguments


def test_1_admin_login_prints_token(harness):
    assert harness.run("admin", "login", env={}) == 0
    assert "PLANNING_TOKEN=admin-tok" in harness.out.getvalue()


@pytest.mark.parametrize("argv, method", [
    (["task", "stop", "a1"], "stop_task"),
    (["task", "list"], "running_tasks"),
    (["review", "ask", "is it ok?", "--context", "a.py"], "ask_reviewer"),
    (["client", "install-hooks"], "install_hooks"),
    (["client", "exchanges", "--last", "3"], "list_exchanges"),
    (["review", "log", "--review", "rev-1", "--last", "3"], "review_log"),
    (["review", "log"], "review_log"),
    (["halt"], "halt"),
    (["resume"], "resume"),
])
def test_1_local_commands_call_local_client_only(harness, argv, method):
    assert harness.run(*argv) == 0
    assert [name for name, _ in harness.local.calls] == [method]
    assert harness.api.calls == []


@pytest.mark.parametrize("argv, method, arguments", [
    (["evidence", "commit"], "evidence_commit", {"rev": "HEAD", "repo": "."}),
    (["evidence", "commit", "--rev", "abc123", "--repo", "/w/repo"], "evidence_commit", {"rev": "abc123", "repo": "/w/repo"}),
    (["evidence", "file", "src/maze.js", "--rev", "abc", "--lines", "3-9", "--repo", "/w/repo"], "evidence_file",
     {"path": "src/maze.js", "rev": "abc", "lines": "3-9", "repo": "/w/repo"}),
    (["evidence", "file", "src/maze.js"], "evidence_file",
     {"path": "src/maze.js", "rev": "HEAD", "lines": None, "repo": "."}),
    (["evidence", "run", "--dir", "/w/repo", "--", "npm", "test", "--", "-x"], "evidence_run",
     {"argv": ["npm", "test", "--", "-x"], "cwd": "/w/repo"}),
    (["evidence", "run", "--", "sh", "-c", "make test 2>&1"], "evidence_run",
     {"argv": ["sh", "-c", "make test 2>&1"], "cwd": "."}),
    (["evidence", "messages", "worker-7", "--last", "3"], "evidence_messages", {"agent_id": "worker-7", "last": 3}),
    (["evidence", "agent-text", "worker-7", "2"], "evidence_agent_text", {"agent_id": "worker-7", "number": 2}),
])
def test_evidence_commands_call_the_local_client_only(harness, argv, method, arguments):
    """Build log #153: the local client captures; nothing goes to the server from the cli itself."""
    assert harness.run(*argv) == 0, harness.err.getvalue()
    assert harness.local.calls == [(method, arguments)]
    assert harness.api.calls == []


def test_evidence_run_needs_a_command(harness):
    assert harness.run("evidence", "run", "--dir", "/w") == 2
    assert harness.local.calls == []


def test_review_serve_calls_local_client_with_options(harness):
    assert harness.run("review", "serve", "--project", "4", "--profile", "haiku", "--backend", "pi",
                       "--model", "m", "--granularity", "bulk", "--poll-seconds", "0.5", "--once") == 0
    assert harness.local.calls == [("serve_reviews", {"project_id": 4, "backend": "pi", "model": "m",
                                                      "poll_seconds": 0.5, "once": True, "profile": "haiku",
                                                      "granularity": "bulk"})]
    assert harness.api.calls == []
    assert harness.run("review", "serve", "--project", "4") == 0
    assert harness.local.calls[-1] == ("serve_reviews", {"project_id": 4, "backend": None, "model": None,
                                                         "poll_seconds": 5.0, "once": False, "profile": None,
                                                         "granularity": None})


def test_review_serve_needs_a_token(harness):
    assert harness.run("review", "serve", "--project", "4", env={}) == 2
    assert harness.local.calls == []


def test_1_task_start_builds_request(harness):
    assert harness.run("task", "start", "3", "--agent", "a1", "--token", "wt", "--dir", "/w", "--role", "planner") == 0
    name, arguments = harness.local.calls[0]
    assert name == "start_task"
    assert arguments["request"] == TaskStartRequest(3, "a1", "planner", "wt", Path("/w"))


def test_task_start_passes_the_gap_check_wait_and_the_resume_age_zero_included(harness):
    """Roadmap step 12: --gap-check-wait and --resume-max-age-hours (0 = never resume)."""
    assert harness.run("task", "start", "3", "--agent", "a1", "--token", "wt", "--dir", "/w", "--gap-check-wait",
                       "30", "--resume-max-age-hours", "0") == 0
    request = harness.local.calls[0][1]["request"]
    assert (request.gap_check_wait_seconds, request.resume_max_age_hours) == (30.0, 0.0)


def test_task_start_reads_the_worker_token_from_a_file(harness, tmp_path):
    """Roadmap step 9: the planner printed a worker token. `--token-file` keeps it off the command line (#148)."""
    token_file = tmp_path / "tokens" / "w.token"
    token_file.parent.mkdir()
    token_file.write_text("wt-secret\n")
    assert harness.run("task", "start", "3", "--agent", "a1", "--token-file", str(token_file), "--dir", "/w") == 0
    assert harness.local.calls[0][1]["request"].token == "wt-secret"
    assert harness.run("task", "start", "3", "--agent", "a1", "--dir", "/w") == 2       # neither --token nor a file


def test_task_assign_writes_the_worker_token_to_a_file_and_never_prints_it(tmp_path):
    """Roadmap step 9: "Where the planner put things. ... the worker token at `~/.config/`"; tokens are never printed
    and never written outside the work directory: `task assign --token-file` writes it owner-only (#148)."""
    api = RecordingPlanningApiClient(responses={"assign": {"node_id": 3, "worker_token": "wt-secret",
                                                           "branch": "task/3-x"}})
    command_line = PlanningCommandLine(CliDependencies(
        api_factory=lambda settings: api, local_client_factory=lambda settings: RecordingLocalClient(),
        admin_login_factory=lambda api: _FakeLogin(),
        settings_from_environment=lambda env: ClientSettings("https://127.0.0.1:8443", None, env.get("PLANNING_TOKEN")),
        launch_guidance_editor=lambda: None))
    out = io.StringIO()
    token_file = tmp_path / "tokens" / "w3.token"
    assert command_line.run(["task", "assign", "3", "--agent", "w", "--token-file", str(token_file)], ENV, out,
                            io.StringIO()) == 0
    assert "wt-secret" not in out.getvalue()
    assert json.loads(out.getvalue())["worker_token_file"] == str(token_file)
    assert token_file.read_text() == "wt-secret" and oct(token_file.stat().st_mode & 0o777) == "0o600"
    assert api.calls == [("assign", {"node_id": 3, "agent_id": "w", "branch": None})]


@pytest.mark.parametrize("error", [NotFound("no node 9"), Forbidden("nope"), Invalid("bad state"),
                                   ApiError(500, {"detail": "boom"})])
def test_2_contract_errors_exit_1_with_message_on_stderr(command_line_class, error):
    harness = Harness(command_line_class, api_error=error)
    assert harness.run("nodes", "get", "9") == 1
    assert harness.err.getvalue().strip()
    assert harness.out.getvalue() == ""


@pytest.mark.parametrize("argv", [["nodes", "get"], ["nodes", "get", "not-an-int"], ["no-such-command"], []])
def test_2_bad_usage_exits_2(harness, argv):
    assert harness.run(*argv) == 2
    assert harness.api.calls == []


def test_3_missing_token_fails_before_any_request(harness):
    assert harness.run("me", env={"PLANNING_URL": "https://127.0.0.1:8443"}) != 0
    assert "PLANNING_TOKEN" in harness.err.getvalue()
    assert harness.api.calls == []


def test_4_cite_exchange_calls_reference_sync_only(harness):
    assert harness.run("cite-exchange", "x1") == 0
    assert harness.local.calls == [("cite_exchange", {"local_exchange_id": "x1"})]
    assert harness.api.calls == []


def test_5_load_file_sends_file_and_url_sends_url(harness, tmp_path):
    file_path = tmp_path / "doc.md"
    file_path.write_text("# hi")
    assert harness.run("load", str(file_path)) == 0
    assert harness.run("load", "https://example.com/page") == 0
    assert harness.run("load", "--search", "postgres locks") == 0
    calls = [arguments for name, arguments in harness.api.calls if name == "reader_load"]
    assert Path(calls[0]["file_path"]) == file_path and calls[0].get("url") is None
    assert calls[1]["url"] == "https://example.com/page" and calls[1].get("file_path") is None
    assert calls[2]["search_terms"] == "postgres locks"


def test_6_no_branching_on_roles_or_states():
    cli_dir = Path(cli_package.__file__).parent
    pattern = re.compile(r"^\s*(if|elif|match)\b.*\b(role|state)s?\b", re.MULTILINE)
    offenders = {path.name: pattern.findall(path.read_text()) for path in cli_dir.glob("*.py")}
    assert {name: hits for name, hits in offenders.items() if hits} == {}


def test_guidance_editor_launches_locally(harness):
    assert harness.run("guidance-editor", env={}) == 0
    assert harness.editor_launches == 1
    assert harness.api.calls == []


def test_quote_key_mint_is_stored_by_client_credentials():
    """Spec: `credentials quote-key` -> POST /credentials/quote-key (stored by client_credentials)."""
    stored = []
    api = RecordingPlanningApiClient(responses={"mint_quote_key": {"token": "qk-1"}})
    command_line = PlanningCommandLine(CliDependencies(
        api_factory=lambda settings: api, local_client_factory=lambda settings: RecordingLocalClient(),
        admin_login_factory=lambda api: _FakeLogin(),
        settings_from_environment=lambda env: ClientSettings("https://127.0.0.1:8443", None, env.get("PLANNING_TOKEN")),
        launch_guidance_editor=lambda: None, store_quote_key=stored.append))
    out = io.StringIO()
    assert command_line.run(["credentials", "quote-key", "--label", "laptop"], ENV, out, io.StringIO()) == 0
    assert stored == ["qk-1"]
    # build log #157: the key is kept only by client_credentials (keyring / sealed file): never printed, no file
    assert "qk-1" not in out.getvalue() and json.loads(out.getvalue()) == {"stored": "client credentials"}


def test_quote_key_takes_no_token_file(tmp_path):
    api = RecordingPlanningApiClient(responses={"mint_quote_key": {"token": "qk-1"}})
    code = _command_line(api, []).run(["credentials", "quote-key", "--label", "l", "--token-file", str(tmp_path / "t")],
                                      ENV, io.StringIO(), io.StringIO())
    assert code != 0 and not (tmp_path / "t").exists() and api.calls == []


def _command_line(api, stored=None, login=None):
    return PlanningCommandLine(CliDependencies(
        api_factory=lambda settings: api, local_client_factory=lambda settings: RecordingLocalClient(),
        admin_login_factory=lambda api: login or _FakeLogin(),
        settings_from_environment=lambda env: ClientSettings("https://127.0.0.1:8443", None, env.get("PLANNING_TOKEN")),
        launch_guidance_editor=lambda: None, store_quote_key=(stored.append if stored is not None else lambda t: None)))


@pytest.mark.parametrize("argv, method", [
    (["credentials", "mint", "--role", "planner", "--project", "1", "--agent", "p1"], "mint_credential"),
])
def test_credentials_token_file_writes_the_token_owner_only_and_never_prints_it(tmp_path, argv, method):
    """Roadmap step 10: "`credentials quote-key` and `credentials mint` print tokens; they need `--token-file`"."""
    stored = []
    api = RecordingPlanningApiClient(responses={method: {"id": "cred-1", "token": "tok-secret"}})
    out = io.StringIO()
    token_file = tmp_path / "tokens" / "t.token"
    assert _command_line(api, stored).run([*argv, "--token-file", str(token_file)], ENV, out, io.StringIO()) == 0
    assert "tok-secret" not in out.getvalue()
    assert json.loads(out.getvalue()) == {"id": "cred-1", "token_file": str(token_file)}
    assert token_file.read_text() == "tok-secret" and oct(token_file.stat().st_mode & 0o777) == "0o600"
    assert "token_file" not in api.calls[0][1]
    assert stored == []


def test_admin_login_reads_the_password_from_a_file_and_writes_the_token_to_a_file(tmp_path):
    """Roadmap step 10: "There is no admin login without a display." The password comes from a file the user wrote;
    the session token goes to a file and is not printed."""
    password_file = tmp_path / "admin.pw"
    password_file.write_text("pw-1\n")
    api = RecordingPlanningApiClient(responses={"start_admin_session": {"token": "admin-secret"}})
    out = io.StringIO()
    token_file = tmp_path / "tokens" / "admin.token"
    command_line = PlanningCommandLine(CliDependencies(
        api_factory=lambda settings: api, local_client_factory=lambda settings: RecordingLocalClient(),
        admin_login_factory=lambda api: (_ for _ in ()).throw(AssertionError("no popup")),
        settings_from_environment=lambda env: ClientSettings("https://127.0.0.1:8443", None, env.get("PLANNING_TOKEN")),
        launch_guidance_editor=lambda: None))
    assert command_line.run(["admin", "login", "--password-file", str(password_file), "--token-file",
                             str(token_file)], {}, out, io.StringIO()) == 0
    assert api.calls == [("start_admin_session", {"password": "pw-1"})]
    assert "admin-secret" not in out.getvalue() and "pw-1" not in out.getvalue()
    assert token_file.read_text() == "admin-secret" and oct(token_file.stat().st_mode & 0o777) == "0o600"


def test_admin_login_with_a_wrong_password_file_fails_without_retrying(tmp_path):
    password_file = tmp_path / "admin.pw"
    password_file.write_text("pw-bad-7")
    api = RecordingPlanningApiClient(raise_error=Forbidden("bad password"))
    err = io.StringIO()
    assert _command_line(api).run(["admin", "login", "--password-file", str(password_file)], {}, io.StringIO(),
                                  err) == 1
    assert len(api.calls) == 1 and "pw-bad-7" not in err.getvalue()


def test_install_hooks_can_target_a_project_settings_file(harness, tmp_path):
    """Roadmap step 10: "`install-hooks` can't write to a project's own `.claude/settings.json`"."""
    target = tmp_path / ".claude" / "settings.json"
    assert harness.run("client", "install-hooks", "--settings", str(target)) == 0
    assert harness.local.calls == [("install_hooks", {"settings_path": str(target)})]
