"""Contract tests for http_api (spec: planning/05-spec-http-api.md). FastAPI TestClient with a
recording CommandRunner and the authentication fake. Routing is real thin code, so these run now."""
import inspect
import json
from datetime import datetime, timezone
import stat
from unittest import mock

import pytest
from cryptography import x509
from fastapi.testclient import TestClient

from planning_system.api_client.fakes import FakePlanningApiClient
from planning_system.api_client.interface import PlanningApiClientInterface
from planning_system.api_client.types import ClientSettings
from planning_system.capture_signing import CAPTURE_PATHS, sign_capture_request
from planning_system.configuration import ConfigSection
from planning_system.contract import Forbidden, Invalid, NotFound, Principal
from planning_system.prompt_builder.guidance_interface import GuidanceService
from planning_system.prompt_builder.guidance_types import RoleGuidance
from planning_system.prompt_builder.task_presets import PresetChoice
from planning_system.server.domain.project_tree import Node
from planning_system.server import commands as C
from planning_system.server.commands.catalog import ROUTES
from planning_system.server.commands.fakes import RecordingCommandRunner
from planning_system.server.domain.access.fakes import TablePermissionPolicy
from planning_system.server.domain.authentication.fakes import (FakeAuthentication, FakeClock,
                                                                InMemoryCredentialStorage)
from planning_system.server.domain.authentication.types import IssuedCredential
from planning_system.server.domain.content_review import ReviewedWith
from planning_system.server.domain.context_assembly.types import AssembledContext
from planning_system.server.domain.references.types import Citation, Reference
from planning_system.server.domain.session_brief import SessionBrief
from planning_system.server.http_api import create_app, serve
from planning_system.server.http_api import dependencies as http_dependencies
from planning_system.server.http_api.tls import ensure_self_signed_cert

ROUTERS = [
    {"router": "planning_system.server.http_api.command_routes:router"},
    {"router": "planning_system.server.http_api.reference_routes:router"},
    {"router": "planning_system.server.http_api.guidance_routes:router"},
]


class StubGuidance(GuidanceService):
    def guidance_for(self, role, node_preset=None, labels=()):
        return RoleGuidance(role=role, template=role.title(), text=f"{role} text")

    def preset_choice(self, role, node_preset=None, labels=()):
        return PresetChoice(node_preset or "Careful developer", "node" if node_preset else "default", "stub")

    def preset_names(self):
        return ("Tech spike", "Bug fix")

    def templates(self):
        return {"rolePresets": {}, "presets": []}

    def rules(self):
        return []

    def planning_levels(self):
        return ("One", "Two")


SAMPLE_RESULTS = {
    C.GetSessionBrief: SessionBrief(5, "worker", "You are the WORKER"),
    C.GetNode: Node(5, 1, 0, "T", "build", "assigned", frozenset({"tech spike"}), "s",
                    datetime(2026, 12, 2, tzinfo=timezone.utc), None, None, None, preset="Bug fix"),
    C.RotateCredential: IssuedCredential("tok", "cred-1", Principal("a", "worker")),
    C.AssembleNodeContext: AssembledContext(5, "text", (1, 5)),
    C.CiteCacheItem: Citation("tmp-1", 1, 2),
    C.RenderCitation: "line",
    C.StoreUserExchange: Reference("ref-1", "user_exchange", "m", "sha"),
    C.StoreCapturedEvidence: Reference("ref-2", "command_run", "ok", "sha", {"exit_code": "0"}, "w-1"),
}


@pytest.fixture
def server():
    auth = FakeAuthentication(InMemoryCredentialStorage(), TablePermissionPolicy(), FakeClock())
    runner = RecordingCommandRunner(respond=lambda command, _: SAMPLE_RESULTS.get(type(command), {"ok": True}))
    app = create_app(ConfigSection("http_api", {"routers": ROUTERS}), runner, auth,
                     {http_dependencies.guidance_service: StubGuidance})
    admin = auth.start("admin-pw")
    client = TestClient(app, raise_server_exceptions=False)
    client.headers["Authorization"] = f"Bearer {admin.token}"
    return client, runner, admin


# (method, concrete path, json body, query params, expected command)
CASES = [
    ("DELETE", "/admin/sessions", None, None, C.EndAdminSession()),
    ("POST", "/admin/halt", {"project_id": 3, "reason": "stop"}, None, C.HaltSystem(3, "stop")),
    ("POST", "/admin/halt", {}, None, C.HaltSystem(None, "")),
    ("POST", "/admin/unhalt", {"project_id": 3}, None, C.UnhaltSystem(3)),
    ("GET", "/admin/halt", None, None, C.GetHaltState()),
    ("GET", "/me", None, None, C.GetCurrentPrincipal()),
    ("POST", "/credentials", {"role": "worker", "project_id": 1, "scope_node_id": 2, "agent_id": "a"}, None,
     C.MintCredential("worker", 1, 2, "a")),
    ("POST", "/credentials/quote-key", {"install_label": "laptop"}, None, C.MintQuoteKey("laptop")),
    ("POST", "/credentials/7/revoke", None, None, C.RevokeCredential("7")),
    ("POST", "/credentials/7/rotate", None, None, C.RotateCredential("7")),
    ("POST", "/agents", {"agent_id": "a", "host": "h", "model": "m"}, None,
     C.RegisterAgent("a", {"host": "h", "model": "m"})),
    ("POST", "/projects", {"title": "P", "context_summary": "c"}, None, C.CreateProject("P", "c")),
    ("POST", "/nodes", {"parent_id": 1, "title": "t", "level_label": "build", "context_summary": "c",
                        "labels": ["x"], "depends_on": [3], "position": 0, "goal_statement": "g"}, None,
     C.CreateNode(1, "t", "build", "c", ("x",), (3,), 0, "g")),
    ("GET", "/nodes", None, {"project_id": 1, "state": "done"}, C.ListNodesByState(1, "done")),
    ("GET", "/nodes/5", None, None, C.GetNode(5)),
    ("GET", "/nodes/5/children", None, None, C.ListChildren(5)),
    ("GET", "/nodes/5/ancestors", None, None, C.ListAncestors(5)),
    ("GET", "/nodes/5/ready-children", None, None, C.ListReadyChildren(5)),
    ("PATCH", "/nodes/5", {"title": "new", "branch": "b"}, None, C.UpdateNode(5, {"title": "new", "branch": "b"})),
    ("PATCH", "/nodes/5", {"preset": "bug fix"}, None,                                    # build log #171
     C.UpdateNode(5, {"preset": "bug fix"}, ("Tech spike", "Bug fix"))),
    ("POST", "/nodes/5/move", {"new_parent_id": 2, "position": 1}, None, C.MoveNode(5, 2, 1)),
    ("POST", "/nodes/5/state", {"state": "done"}, None, C.SetNodeState(5, "done")),
    ("POST", "/nodes/5/assign", {"agent_id": "a", "branch": "b"}, None, C.AssignTask(5, "a", "b")),
    ("POST", "/nodes/5/assign", {"agent_id": "a"}, None, C.AssignTask(5, "a", None)),       # build log #91
    ("POST", "/nodes/5/supplementary", {"kind": "tech_spike", "title": "t", "context_summary": "c"}, None,
     C.CreateSupplementaryTask(5, "tech_spike", "t", "c")),
    ("POST", "/nodes/5/supplementary", {"kind": "requirement_request", "title": "t", "context_summary": "c",
                                        "goal_statement": "g", "challenges": "G1"}, None,
     C.CreateSupplementaryTask(5, "requirement_request", "t", "c", "g", "G1")),
    ("POST", "/nodes/5/content", {"text": "x", "tags": ["t"]}, None, C.AddNodeContent(5, "x", ("t",))),
    ("POST", "/nodes/5/content", {"text": "x", "type": "Solution", "references": ["[ref-1:1-1]"], "under": "G1"},
     None, C.AddNodeContent(5, "x", (), "Solution", ("[ref-1:1-1]",), "G1")),
    ("PUT", "/nodes/5/content/Sn1", {"text": "y"}, None, C.ReplaceNodeContent(5, "Sn1", "y")),
    ("PUT", "/nodes/5/content/Sn1", {"text": "y", "tags": ["note"], "type": "Context"}, None,
     C.ReplaceNodeContent(5, "Sn1", "y", ("note",), "Context")),
    ("POST", "/nodes/5/submit", None, None, C.SubmitNode(5)),
    ("POST", "/nodes/5/gap-check", None, None, C.CheckTaskGaps(5)),
    ("POST", "/knowledge-bases", {"title": "t", "summary": "s"}, None, C.CreateKnowledgeBase("t", "s")),
    ("GET", "/knowledge-bases", None, None, C.ListKnowledgeBases()),
    ("POST", "/knowledge-bases/3/exposure", {"project_id": 1}, None, C.SetKnowledgeBaseExposure(3, 1, True)),
    ("POST", "/knowledge-bases/3/worker-default", {"project_id": 1}, None,
     C.SetKnowledgeBaseWorkerDefault(3, 1, True)),
    ("POST", "/knowledge-bases/3/worker-default", {"project_id": 1, "on": False}, None,
     C.SetKnowledgeBaseWorkerDefault(3, 1, False)),
    ("PUT", "/nodes/5/kb-whitelist", {"kb_ids": [3, 4]}, None, C.SetNodeKnowledgeBaseWhitelist(5, (3, 4))),
    ("GET", "/nodes/5/kb-whitelist", None, None, C.GetNodeKnowledgeBaseWhitelist(5)),
    ("GET", "/knowledge-bases/3/toc", None, None, C.GetKnowledgeBaseToc(3)),
    ("GET", "/knowledge-bases/3/pages/4", None, None, C.GetKnowledgeBasePage(3, 4)),
    ("POST", "/knowledge-bases/3/pages", {"title": "t", "summary": "s", "text": "x", "parent_id": 2}, None,
     C.WriteKnowledgeBasePage(3, "t", "s", "x", 2, None)),
    ("GET", "/knowledge-bases/3/search", None, {"terms": "blue walls"}, C.SearchKnowledgeBase(3, "blue walls")),
    ("POST", "/knowledge-bases/3/proposals", {"node_id": 5, "title": "t", "summary": "s", "text": "x"}, None,
     C.ProposeKnowledgeBaseEntry(3, 5, "t", "s", "x", None)),
    ("GET", "/projects/1/kb-proposals", None, None, C.ListKnowledgeBaseProposals(1)),
    ("POST", "/nodes/5/content/2/kb-merge", {"page_id": 4}, None, C.MergeKnowledgeBaseProposal(5, "2", None, 4)),
    ("POST", "/nodes/5/content/2/kb-reject", {"note": "n"}, None, C.RejectKnowledgeBaseProposal(5, "2", "n")),
    # the project's GSN argument (build log #124)
    ("GET", "/projects/1/argument", None, None, C.GetProjectArgument(1)),
    ("POST", "/projects/1/argument/links", {"relationship": "SupportedBy", "source": "S1", "target": "N5"}, None,
     C.LinkArgument(1, "SupportedBy", "S1", "N5")),
    ("POST", "/projects/1/argument/links/remove", {"relationship": "Challenges", "source": "N6", "target": "G1"},
     None, C.UnlinkArgument(1, "Challenges", "N6", "G1")),
    ("GET", "/nodes/5/content", None, None, C.ListNodeContent(5)),
    ("POST", "/nodes/5/content/Sn1/status", {"status": "resolved", "note": "n", "tags": ["note"]}, None,
     C.SetContentStatus(5, "Sn1", "resolved", "n", ("note",))),
    ("POST", "/nodes/5/content/Sn1/status", {"status": "withdrawn", "note": "n", "type": "Justification"}, None,
     C.SetContentStatus(5, "Sn1", "withdrawn", "n", (), "Justification")),
    ("GET", "/reviews", None, {"project_id": 1, "status": "failed", "node_id": 5},
     C.ListReviews(1, "failed", 5)),
    ("POST", "/reviews/take", {"project_id": 1}, None, C.TakeReview(1)),
    ("POST", "/reviews/rev-1/verdict", {"passed": False, "reason": "r", "suggested_title": "t"}, None,
     C.SubmitReviewVerdict("rev-1", False, "r", "t")),
    ("POST", "/reviews/rev-1/release", None, None, C.ReleaseReview("rev-1")),
    ("POST", "/reviews/rev-1/override", {"note": "user confirmed"}, None, C.OverrideReview("rev-1", "user confirmed")),
    ("POST", "/reviews/rev-1/verdict", {"passed": False, "reason": "r", "findings": ["ref-a"]}, None,
     C.SubmitReviewVerdict("rev-1", False, "r", None, ("ref-a",))),
    ("POST", "/reviews/rev-1/verdict", {"passed": True, "reason": "r", "reviewed_with": {
        "backend": "claude_code", "model": "haiku", "profile": "haiku-compare", "granularity": "both",
        "prompt_version": "abc"}}, None,
     C.SubmitReviewVerdict("rev-1", True, "r", None, (), ReviewedWith("claude_code", "haiku", "haiku-compare",
                                                                     "both", "abc"))),
    ("POST", "/references/ref-a/supersede", {"project_id": 1, "new_reference_id": "ref-b"}, None,
     C.SupersedeReference(1, "ref-a", "ref-b")),                        # build log #100
    ("GET", "/references/search", None, {"q": "cache ttl", "limit": 3}, C.SearchReferences("cache ttl", 3)),
    ("GET", "/reviews/rev-1", None, None, C.GetReview("rev-1")),
    ("GET", "/nodes/5/context", None, None, C.AssembleNodeContext(5)),
    ("GET", "/nodes/5/brief", None, None, C.GetSessionBrief(5, "worker", ("One", "Two"))),
    ("GET", "/nodes/5/brief", None, {"role": "planner"}, C.GetSessionBrief(5, "planner", ("One", "Two"))),
    ("POST", "/reader/load", {"url": "https://x"}, None, C.LoadIntoReader(url="https://x")),
    ("GET", "/reader/tmp-1/toc", None, None, C.ReaderToc("tmp-1")),
    ("GET", "/reader/tmp-1/get", None, {"section": "2"}, C.ReaderGet("tmp-1", {"section": "2"})),
    ("POST", "/reader/search", {"terms": "q", "ids": ["tmp-1"], "context": 2}, None,
     C.ReaderSearch("q", ("tmp-1",), {"context": 2})),
    ("POST", "/reader/tmp-1/json", {"flags": ["--keys"]}, None, C.ReaderJson("tmp-1", ("--keys",))),
    ("GET", "/reader/tmp-1/lines", None, {"start": 1, "end": 3}, C.ReaderLines("tmp-1", 1, 3)),
    ("POST", "/reader/cite", {"id": "tmp-1", "start_line": 1, "end_line": 2}, None, C.CiteCacheItem("tmp-1", 1, 2)),
    ("GET", "/references/ref-1", None, None, C.GetReference("ref-1")),
    ("GET", "/references/ref-1/lines", None, {"start": 2, "end": 4}, C.ReadReferenceLines("ref-1", 2, 4)),
    ("POST", "/references/render", {"citation": "[ref-1:1-2]"}, None, C.RenderCitation("[ref-1:1-2]")),
    ("POST", "/references/user-exchange", {"session_id": "s", "user_message": "m", "pre_text": "p",
                                           "captured_at": "2026-11-30T17:00:00+00:00"}, None,
     C.StoreUserExchange("s", "m", "p", "2026-11-30T17:00:00+00:00")),
    ("POST", "/references/captured", {"origin": "command_run", "text": "ok", "metadata": {"exit_code": "0"},
                                      "owner": "w-1"}, None,
     C.StoreCapturedEvidence("command_run", "ok", {"exit_code": "0"}, "w-1")),          # build log #153
]


def test_1_every_route_hands_its_command_and_principal_to_the_runner(server):
    client, runner, admin = server
    covered = set()
    for method, path, body, params, expected in CASES:
        response = (_signed_capture(client, admin.token, path, body) if path in CAPTURE_PATHS
                    else client.request(method, path, json=body, params=params))
        assert response.status_code == 200, (path, response.text)
        command, principal = runner.last
        assert command == expected, path
        assert principal == admin.principal
        assert principal.credential_id == admin.credential_id
        covered.add(type(command))
    response = client.post("/admin/sessions", json={"password": "pw"}, headers={"Authorization": ""})
    assert response.status_code == 200 and runner.last == (C.StartAdminSession("pw"), None)
    covered.add(C.StartAdminSession)
    assert covered == set(ROUTES.values())


def _signed_capture(client, token, path, body, headers=None):
    content = json.dumps(body).encode("utf-8")
    headers = headers if headers is not None else sign_capture_request(token, "POST", path, content)
    return client.post(path, content=content, headers={"Content-Type": "application/json", **headers})


@pytest.mark.parametrize("path, body", [
    ("/references/user-exchange", {"session_id": "s", "user_message": "m", "pre_text": "p",
                                   "captured_at": "2026-11-30T17:00:00+00:00"}),
    ("/references/captured", {"origin": "command_run", "text": "ok", "metadata": {}, "owner": "w-1"}),
])
def test_1f_capture_routes_refuse_requests_not_in_the_capture_format(server, path, body):
    """Build log #158: an ad-hoc call with the key alone, a changed body or a replay is refused (403)."""
    client, runner, admin = server
    assert client.post(path, json=body).status_code == 403
    content = json.dumps(body).encode("utf-8")
    headers = sign_capture_request(admin.token, "POST", path, content)
    changed = {**body, "pre_text" if "pre_text" in body else "text": "faked"}
    assert _signed_capture(client, admin.token, path, changed, headers).status_code == 403
    assert runner.calls == []
    assert _signed_capture(client, admin.token, path, body, headers).status_code == 200
    assert _signed_capture(client, admin.token, path, body, headers).status_code == 403     # replay
    assert len(runner.calls) == 1


def test_1e_brief_returns_its_text(server):
    client, _, _ = server
    assert client.get("/nodes/5/brief").json()["text"] == "You are the WORKER"


def test_1c_take_review_with_nothing_pending_is_204(server):
    client, runner, _ = server
    runner.respond = lambda command, _: None
    response = client.post("/reviews/take", json={"project_id": 1})
    assert response.status_code == 204 and response.content == b""


def test_1d_conflict_is_409(server):
    from planning_system.contract import Conflict
    client, runner, _ = server
    runner.error = Conflict("not the holder")
    response = client.post("/reviews/rev-1/verdict", json={"passed": True, "reason": "ok"})
    assert response.status_code == 409 and response.json() == {"error": "Conflict", "detail": "not the holder"}


def test_1b_app_serves_exactly_the_catalog_routes_plus_guidance(server):
    client, _, _ = server
    served = {(m, r.path) for r in client.app.routes if hasattr(r, "methods") and not r.path.startswith(
        ("/docs", "/openapi", "/redoc")) for m in r.methods if m != "HEAD"}
    guidance = {("GET", "/guidance/templates"), ("GET", "/guidance/rules"), ("GET", "/guidance/{role}"),
                ("GET", "/guidance/{role}/preset")}
    assert served == set(ROUTES) | guidance


@pytest.mark.parametrize("headers", [{"Authorization": ""}, {"Authorization": "Bearer nope"},
                                     {"Authorization": "Basic abc"}])
def test_2_missing_or_unknown_token_is_403(server, headers):
    client, runner, _ = server
    assert client.get("/me", headers=headers).status_code == 403
    assert client.get("/reader/x/toc", headers=headers).status_code == 403
    assert client.get("/guidance/worker", headers=headers).status_code == 403
    assert runner.calls == []


@pytest.mark.parametrize("error,status,kind", [(NotFound("n"), 404, "NotFound"), (Forbidden("f"), 403, "Forbidden"),
                                               (Invalid("i"), 422, "Invalid")])
def test_3_domain_errors_map_to_status_with_error_and_detail(server, error, status, kind):
    client, runner, _ = server
    runner.error = error
    for path in ("/nodes/1", "/references/r"):
        response = client.get(path)
        assert response.status_code == status
        assert response.json() == {"error": kind, "detail": str(error)}


def test_3b_unexpected_error_is_500_without_internals(server):
    client, runner, _ = server
    runner.error = RuntimeError("secret table name")
    response = client.get("/nodes/1")
    assert response.status_code == 500
    assert "secret" not in response.text and "Traceback" not in response.text


def test_4_bad_request_body_is_422(server):
    client, runner, _ = server
    assert client.post("/nodes", json={"title": "missing fields"}).status_code == 422
    assert client.get("/nodes/not-a-number").status_code == 422
    assert client.post("/reader/load", json={}).status_code == 422          # command validation -> Invalid
    assert client.post("/nodes/1/supplementary", json={"kind": "x", "title": "t",
                                                       "context_summary": "c"}).status_code == 422
    assert runner.calls == []


def test_5_configured_routers_are_mounted(server):
    client, _, _ = server
    paths = {r.path for r in client.app.routes}
    assert {"/reader/load", "/references/{reference_id}", "/guidance/{role}", "/nodes/{node_id}"} <= paths
    assert client.get("/guidance/worker").json()["text"] == "worker text"


def test_6_self_signed_cert_created_once_and_reused(tmp_path):
    cert, key = ensure_self_signed_cert(tmp_path / "certs")
    first = cert.read_bytes()
    assert ensure_self_signed_cert(tmp_path / "certs") == (cert, key)
    assert cert.read_bytes() == first
    assert stat.S_IMODE(key.stat().st_mode) == 0o600
    san = x509.load_pem_x509_certificate(first).extensions.get_extension_for_class(x509.SubjectAlternativeName)
    assert "localhost" in san.value.get_values_for_type(x509.DNSName)
    assert "127.0.0.1" in {str(ip) for ip in san.value.get_values_for_type(x509.IPAddress)}


def test_7_serve_binds_localhost_by_default_with_tls(tmp_path):
    with mock.patch("planning_system.server.http_api.serving.uvicorn.run") as run:
        serve("APP", ConfigSection("http_api", {"cert_dir": str(tmp_path), "port": 9999}))
    args, kwargs = run.call_args
    assert args == ("APP",) and kwargs["host"] == "127.0.0.1" and kwargs["port"] == 9999
    assert kwargs["ssl_certfile"].endswith("server.crt") and kwargs["ssl_keyfile"].endswith("server.key")


def test_8_no_server_access_header_is_needed(server):
    client, _, _ = server
    assert client.get("/me").status_code == 200
    assert "X-Server-Access" not in client.headers


SAMPLE_ARGS = {
    "start_admin_session": ("pw",), "end_admin_session": (), "me": (),
    "mint_credential": ("worker", 1, 2, "a"), "mint_quote_key": ("l",), "revoke_credential": (7,),
    "rotate_credential": (7,), "register_agent": ("a",), "create_project": ("P", "c"),
    "create_node": (1, "t", "build", "c"), "nodes_by_state": (1, "done"), "get_node": (5,),
    "children": (5,), "ancestors": (5,), "ready_children": (5,), "update_node": (5,), "move_node": (5, 2, 1),
    "set_state": (5, "done"), "assign": (5, "a", "b"), "create_supplementary_task": (5, "tech_spike", "t", "c"), "gap_check": (5,),
    "create_knowledge_base": ("t", "s"), "list_knowledge_bases": (), "set_knowledge_base_exposure": (3, 1),
    "knowledge_base_toc": (3,), "knowledge_base_page": (3, 4), "write_knowledge_base_page": (3, "t", "s", "x"),
    "search_knowledge_base": (3, "blue"), "propose_knowledge_base_entry": (3, 5, "t", "s", "x"),
    "knowledge_base_proposals": (1,), "merge_knowledge_base_proposal": (5, "2"),
    "reject_knowledge_base_proposal": (5, "2", "n"),
    "set_knowledge_base_worker_default": (3, 1), "set_node_knowledge_base_whitelist": (5, [3]),
    "node_knowledge_base_whitelist": (5,),
    "add_content": (5, "x"), "replace_content": (5, 9, "y"), "context": (5,), "brief": (5, "planner"),
    "content_list": (5,), "resolve_content": (5, "Sn1", "n"), "withdraw_content": (5, "Sn1", "n"),
    "reader_toc": ("r",),
    "reader_get": ("r",), "reader_search": ("q",), "reader_json": ("r", ["--keys"]), "reader_lines": ("r", 1, 2),
    "reader_cite": ("r", 1, 2), "get_reference": (9,), "reference_lines": (9,), "render_citation": ("c",),
    "store_user_exchange": ("s", "m", "p", "2026-11-30T17:00:00+00:00"), "store_captured_evidence": ("command_run", "ok", {}, "w"), "guidance": ("worker", 5), "guidance_templates": (), "preset_choice": (5,),
    "guidance_rules": (), "search_references": ("cache",),
    "submit_node": (5,), "argument_show": (1,), "argument_link": (1, "S1", "N5", "SupportedBy"),
    "argument_unlink": (1, "S1", "N5", "SupportedBy"),
    "supersede_reference": (1, "ref-a", "ref-b"),
    "list_reviews": (1,), "get_review": ("rev-1",), "take_review": (1,),
    "submit_review_verdict": ("rev-1", True, "ok"), "release_review": ("rev-1",),
    "override_review": ("rev-1", "user confirmed"),
    "halt_server": (4, "stop"), "unhalt_server": (4,), "halt_status": (),
}
REVIEW_METHODS = {"list_reviews", "get_review", "take_review", "submit_review_verdict", "release_review",
                  "override_review"}


def test_api_client_route_table_matches_the_server(server):
    """Every api_client method (as the client fake sends it) reaches a server route, not a 404/405/422."""
    client, runner, admin = server
    api = FakePlanningApiClient(ClientSettings("http://testserver", token=admin.token), client._transport)
    methods = [n for n, f in inspect.getmembers(PlanningApiClientInterface)
               if getattr(f, "__isabstractmethod__", False) and n not in ("with_token", "tls_verify")]
    assert set(methods) - {"reader_load"} == set(SAMPLE_ARGS)
    if not any(getattr(r, "path", "").startswith("/reviews") for r in client.app.routes):
        methods = [n for n in methods if n not in REVIEW_METHODS]   # server review routes not merged yet
    for name in methods:
        if name == "reader_load":
            api.reader_load(url="https://x")
        else:
            getattr(api, name)(*SAMPLE_ARGS[name])
