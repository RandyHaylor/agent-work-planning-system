"""In-process end to end: the REAL api_client through the REAL FastAPI app (TestClient transport), real
domain services, CommandRunner and RequestAuthorizer, over the in-memory stores. Walkthrough-1 style:
admin session -> project -> nodes (each submitted and passed) -> planner -> assign (worker token) -> worker
supplementary task -> upload an HTML file into the reader -> toc/search/lines -> cite -> a worker's proposal citing it
-> render -> user exchange via the quote key -> context -> guidance -> revoke cascade -> end session."""
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from planning_system.api_client import ClientSettings
from planning_system.api_client.planning_api_client import PlanningApiClient
from planning_system.configuration import ConfigSection
from planning_system.contract import Conflict, Forbidden, Invalid
from planning_system.server.adapters.fakes import FakeUploadedFileSource
from planning_system.server.composition import SourceFetcherByRequest, build_app, domain_settings
from planning_system.server.domain.authentication.fakes import InMemoryCredentialStorage
from planning_system.server.domain.authentication.password_hashing import PasswordHasher
from planning_system.server.domain.references.ingestion.source_fetcher_port import UploadRequest
from planning_system.server.storage.fakes import InMemoryStorage, in_memory_stores
from tests.planning_system.end_to_end.gsn_world import (ADMIN_PASSWORD, Reviews, chain, decide_all, pass_all,
                                                        passed_node, start)

FIXTURE = Path(__file__).parent / "fixtures" / "caching_guide.html"
ROUTERS = [
    {"router": "planning_system.server.http_api.command_routes:router"},
    {"router": "planning_system.server.http_api.reference_routes:router"},
    {"router": "planning_system.server.http_api.guidance_routes:router"},
]


class PbkdfCredentialStorage(InMemoryCredentialStorage):
    """The real AdminSessionService verifies a PBKDF2 hash (bootstrap stores one)."""

    def __init__(self):
        super().__init__()
        self._pbkdf = PasswordHasher(iterations=1_000).hash(ADMIN_PASSWORD)

    def admin_password_hash(self):
        return self._pbkdf


@pytest.fixture
def http():
    storage = InMemoryStorage(stores=replace(in_memory_stores(), credentials=PbkdfCredentialStorage()))
    section = ConfigSection("server", {"http_api": {"routers": ROUTERS}})
    settings = domain_settings(section, SourceFetcherByRequest({UploadRequest: FakeUploadedFileSource()}))
    return TestClient(build_app(section, storage, settings), raise_server_exceptions=False)


@pytest.fixture
def api(http):
    return PlanningApiClient(ClientSettings("http://testserver"), http._transport)


def test_evidence_check_switches_come_from_config_and_default_on():
    """Roadmap step 6 (build log #144). User: "Keep both switches"; "default is both enabled"."""
    fetcher = SourceFetcherByRequest({UploadRequest: FakeUploadedFileSource()})
    default = domain_settings(ConfigSection("server", {}), fetcher).evidence_checks
    assert (default.user_quotes, default.documents) == (True, True)
    section = ConfigSection("server", {"content_review": {"evidence_checks": {"user_quotes": False}}})
    switched = domain_settings(section, fetcher).evidence_checks
    assert (switched.user_quotes, switched.documents) == (False, True)


def test_review_lease_comes_from_config_and_the_shipped_config_sets_it():
    """Roadmap step 9: "A review left "taken" by a crashed reviewer is never put back in the queue". The timeout
    after which a taken review goes back to the queue is a config value with a default (build log #147)."""
    import json
    from datetime import timedelta
    fetcher = SourceFetcherByRequest({UploadRequest: FakeUploadedFileSource()})
    assert domain_settings(ConfigSection("server", {}), fetcher).review_lease == timedelta(minutes=10)
    section = ConfigSection("server", {"content_review": {"lease_minutes": 3}})
    assert domain_settings(section, fetcher).review_lease == timedelta(minutes=3)
    shipped = json.loads((Path(__file__).parents[3] / "config" / "server.json").read_text())
    assert shipped["server"]["content_review"]["lease_minutes"] == 10


def test_walkthrough(api, http):
    with pytest.raises(Forbidden):
        api.start_admin_session("wrong")
    # admin session (the popup posts the password); project and levels 2-4, each submitted and passed
    admin, project, reviewer = start(api, http)
    assert admin.me()["role"] == "admin"
    modules = chain(admin, reviewer, project)
    plan_id = admin.children(project["id"])[0]["id"]
    with pytest.raises(Invalid):
        admin.create_node(project["id"], "Second plan", "high-level plan", "levels 1-4 are linear")
    # two tasks at level 5: the first may be created right after the other once it passed
    task = passed_node(admin, reviewer, modules["id"], "TTL purge", "build", "Purge expired entries at start.",
                       project["id"])
    later = passed_node(admin, reviewer, modules["id"], "Limits", "build", "Reject large bodies.", project["id"])
    assert plan_id != task["id"]

    # planner for the project (admin mints it)
    planner_credential = admin.mint_credential("planner", project["id"], None, "planner-1")
    planner = api.with_token(planner_credential["token"])
    assert [n["id"] for n in planner.ready_children(modules["id"])] == [task["id"]]
    assert later["id"] not in [n["id"] for n in planner.ready_children(modules["id"])]

    # assign: node + worker token in one call
    assignment = planner.assign(task["id"], "worker-1", "feat/ttl")
    assert (assignment["node"]["assignee"], assignment["node"]["branch"]) == ("worker-1", "feat/ttl")
    worker = api.with_token(assignment["worker_token"])
    me = worker.me()
    assert (me["role"], me["scope_node_id"], me["agent_id"]) == ("worker", task["id"], "worker-1")
    with pytest.raises(Forbidden):
        worker.get_node(later["id"])

    # dev manager (build log #20): a planner may mint a planner in its own project
    assert planner.mint_credential("planner", project["id"], modules["id"], "dev-manager-1")["token"]

    # worker: supplementary task goes right before its own task and into its depends_on
    spike = worker.create_supplementary_task(task["id"], "tech_spike", "Check TTL config", "Where is TTL set?")
    assert spike["id"] in worker.get_node(task["id"])["depends_on"]
    assert "tech spike" in spike["labels"]

    # reader: upload a local HTML file, toc, search, lines
    [loaded] = worker.reader_load(file_path=FIXTURE)
    cache_id = loaded["cache_id"]
    assert loaded["strategy_used"] and loaded["metadata"]["origin_kind"] == "upload"
    assert isinstance(worker.reader_toc(cache_id)["toc"], list)
    hits = worker.reader_search("seventy", [cache_id])["results"]
    [(_, found)] = hits.items()
    line = found[0]["line_number"]
    assert "seventy two hours" in worker.reader_lines(cache_id, line, line)["text"]
    with pytest.raises(Forbidden):
        planner.reader_toc(cache_id)                      # another agent's temp cache

    # cite: the temp item moves into references keeping its id; the worker's turn-in is a proposal
    cited = worker.reader_cite(cache_id, line, line)
    assert cited["reference_id"] == cache_id
    assert cited["citation"] == f"[{cache_id}:{line}-{line}]"
    added = worker.add_content(task["id"], f"TTL is 72 hours {cited['citation']}", ["finding"])
    assert added["element_id"] is None and "proposal" in added["message"]

    # the planner can read the reference because it can read a node that cites it
    rendered = planner.render_citation(cited["citation"])
    assert "seventy two hours" in rendered["text"]
    assert planner.get_reference(cache_id)["origin"] == "document"
    assert "seventy two hours" in planner.reference_lines(cache_id, line, line)["text"]

    # user exchange via the quote key; identical content reuses the stored copy
    quote = api.with_token(admin.mint_quote_key("laptop")["token"])
    first = quote.store_user_exchange("session-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:01+00:00")
    again = quote.store_user_exchange("session-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:02+00:00")
    assert first["reference_id"] == again["reference_id"]
    # build log #78: the returned citation covers exactly the user's line, not the agent's pre-text
    assert first["citation"] == f"[{first['reference_id']}:2-2]"
    assert planner.render_citation(first["citation"])["text"] == "Use 72 hours."
    with pytest.raises(Forbidden):
        worker.store_user_exchange("s", "m", "p", "2026-11-30T17:00:03+00:00")

    # context for the worker's task: ancestors' summaries root first, then its own content
    context = worker.context(task["id"])
    assert context["context"].startswith("We are building a caching service.")
    assert "TTL is 72 hours" in context["context"]

    # guidance from the shipped prompt builder data
    guidance = worker.guidance("worker")
    assert guidance["role"] == "worker" and guidance["text"]

    # revoking the planner revokes the worker token it minted (cascade)
    admin.revoke_credential(planner_credential["credential_id"])
    with pytest.raises(Forbidden):
        worker.me()

    # ending the admin session
    assert admin.end_admin_session() == {"ended": True}
    with pytest.raises(Forbidden):
        admin.me()


def test_citation_checks_drafts_submit_and_review(api, http):
    """Spec tests 11-16 + build log #50, #124: a bad citation -> 422; an element is a draft, reviewed only when its
    node is submitted -> taken by the review-task worker -> fail -> planner sees it -> replace -> resubmit -> pass."""
    admin, project, reviewer = start(api, http)
    modules = chain(admin, reviewer, project)
    task = admin.create_node(modules["id"], "cache lifetime", "build", "How long entries live.",
                             goal_statement="Cache entries expire on time.")
    planner_token = admin.mint_credential("planner", project["id"], None, "planner-1")["token"]
    planner = api.with_token(planner_token)
    worker_token = planner.assign(task["id"], "worker-1", "feat/ttl")["worker_token"]
    worker = api.with_token(worker_token)

    # titles make no claims (spec 16)
    for bad in ("Entries live 72 hours.", "x" * 51, ""):
        with pytest.raises(Invalid):
            planner.update_node(task["id"], title=bad)
    with pytest.raises(Invalid):
        planner.update_node(task["id"], title="ttl [ref-x:1-1]")

    # the user's words, via the quote key
    quote = api.with_token(admin.mint_quote_key("laptop")["token"])
    user_id = quote.store_user_exchange("s-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:04+00:00")["reference_id"]

    # a bad citation -> 422 naming it; nothing stored. Whether a claim is backed is the reviewer's call (#106)
    with pytest.raises(Invalid) as error:
        worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-9]", ["requirement"])
    assert "has 2 lines" in str(error.value)
    with pytest.raises(Invalid):
        planner.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal", references=[f"[{user_id}:2-9]"])
    assert "Entries live" not in worker.context(task["id"])["context"]

    # an element is a draft: no review while the node is built, and the draft blocks new nodes
    goal = planner.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal")
    solution = planner.add_content(task["id"], "The user's answer", gsn_type="Solution",
                                   references=[f"[{user_id}:2-2]"], under=goal["element_id"])
    assert (goal["element_id"], solution["element_id"]) == ("G1", "Sn1") and "draft" in goal["message"]
    reviews = Reviews(http, planner_token)
    assert reviews.list(project["id"], "pending").json() == []
    with pytest.raises(Conflict) as blocked:
        planner.create_node(modules["id"], "cache sizing", "build", "How big.")
    assert f"node {task['id']} is in draft" in str(blocked.value)

    # submit: every draft part is reviewed once
    submitted = planner.submit_node(task["id"])
    assert len(submitted["review_ids"]) == 4      # the node's Goal, G1, Sn1, and the parent's Goal re-reviewed (#134)
    assert planner.submit_node(task["id"])["review_ids"] == []     # nothing changed since
    assert Reviews(http, worker_token).take(project["id"]).status_code == 403   # not on a review task

    packets = {p["element_id"]: p for p in decide_all(reviewer, project["id"], lambda p: (
        p["element_id"] != "G1", "quote does not mention entries", []))}
    goal_packet = packets["G1"]
    assert (goal_packet["kind"], goal_packet["element_type"], goal_packet["judge_type"]) == ("element", "Goal", True)
    [citation] = goal_packet["citations"]
    assert citation["quoted_text"] == "Use 72 hours."
    assert citation["pre_text"] == "How long should entries live?"
    assert packets[f"N{task['id']}"]["judge_type"] is False      # every node is a Goal: no type question
    parent_goal = packets[f"N{modules['id']}"]          # relies on the child Goal's statement, not its quotes (#134)
    assert parent_goal["citations"] == []
    assert parent_goal["relies_on"] == [f"N{task['id']} (Goal) Cache entries expire on time."]
    # two checks, read from the structure (#141): support under it -> argument; none -> evidence
    assert (parent_goal["check"], goal_packet["check"], packets["Sn1"]["check"]) == ("argument", "argument",
                                                                                      "evidence")

    # fail -> the planner sees it; node state unchanged; new nodes still refused
    [seen] = reviews.list(project["id"], "failed").json()
    assert (seen["reason"], seen["content_reference_id"]) == ("quote does not mention entries", f"{project['id']}#G1")
    assert planner.get_node(task["id"])["state"] == "assigned"
    with pytest.raises(Conflict):
        planner.create_node(modules["id"], "cache sizing", "build", "How big.")

    # replace -> a draft again -> resubmit: G1 is reviewed again, its old review superseded, and the node's Goal
    # that relies on G1 is re-reviewed (#136)
    planner.replace_content(task["id"], goal["item"], "Use 72 hours for entries")
    again = planner.submit_node(task["id"])["review_ids"]
    assert len(again) == 2
    statuses = {r["id"]: r["status"] for r in reviews.list(project["id"]).json()}
    assert statuses[seen["id"]] == "superseded" and {statuses[r] for r in again} == {"pending"}
    pass_all(reviewer, project["id"])
    assert planner.create_node(modules["id"], "cache sizing", "build", "How big.")["title"] == "cache sizing"


def test_a_design_decision_is_backed_by_the_users_approval_of_the_planners_proposal(api, http):
    """Build log #141. User 2026-12-01: "Design decisions bottom out in docs or your approval." The planner proposes
    a design; the user's answer is captured (the hooks store it through the quote key, as `planning cite-exchange`
    does) with the proposal as its pre-text; a Solution cites it and gets the evidence check; the design Goal over a
    Strategy over the approval Goal gets the argument check, judged on the elements under it."""
    admin, project, reviewer = start(api, http)
    modules = chain(admin, reviewer, project)
    task = admin.create_node(modules["id"], "cache store", "module specs", "Pick the cache store.",
                             goal_statement="The cache store is chosen.")
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    proposal = "I propose Redis as the cache store, because it has built-in key expiry. Approve?"
    approval = api.with_token(admin.mint_quote_key("laptop")["token"]).store_user_exchange(
        "s-1", "Yes, go with Redis.", proposal, "2026-11-30T17:00:05+00:00")

    design = planner.add_content(task["id"], "Use Redis as the cache store.", gsn_type="Goal")
    strategy = planner.add_content(task["id"], "Argue over the user's approval of the proposed design.",
                                   gsn_type="Strategy", under=design["element_id"])
    approved = planner.add_content(task["id"], "The user approved Redis as the cache store.", gsn_type="Goal",
                                   under=strategy["element_id"])
    solution = planner.add_content(task["id"], "The user's approval of the Redis proposal.", gsn_type="Solution",
                                   references=[approval["citation"]], under=approved["element_id"])
    planner.submit_node(task["id"])

    packets = {p["element_id"]: p for p in pass_all(reviewer, project["id"])}
    evidence = packets[solution["element_id"]]
    assert evidence["check"] == "evidence"
    [cited] = evidence["citations"]
    assert (cited["quoted_text"], cited["pre_text"]) == ("Yes, go with Redis.", proposal)
    goal = packets[design["element_id"]]
    assert goal["check"] == "argument" and goal["citations"] == []
    assert goal["relies_on"] == [f"{strategy['element_id']} (Strategy) Argue over the user's approval of the "
                                 "proposed design.",
                                 f"{approved['element_id']} (Goal, under {strategy['element_id']}) The user approved "
                                 "Redis as the cache store."]
    assert packets[approved["element_id"]]["check"] == "argument"
    assert [c["quoted_text"] for c in packets[approved["element_id"]]["citations"]] == ["Yes, go with Redis."]
    # every part passed: the node is backed and new nodes may follow
    assert planner.create_node(modules["id"], "cache sizing", "module specs", "How big.")["title"] == "cache sizing"


def test_an_agent_cannot_cite_text_it_wrote_except_captured_evidence(api, http):
    """User 2026-12-01: "An agent can't quote its own authored node only other except an admin override"; captured
    evidence the agent triggered itself: "Yes, captured evidence OK". Every write that stores citations: a proposal
    (add, replace), a closing note, an element's references; the admin is exempt."""
    admin, project, reviewer = start(api, http)
    modules = chain(admin, reviewer, project)
    task = admin.create_node(modules["id"], "maze logic", "build", "Maze generator.",
                             goal_statement="The maze generator works.")
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    worker = api.with_token(planner.assign(task["id"], "worker-1", "feat/maze")["worker_token"])
    quote = api.with_token(admin.mint_quote_key("laptop")["token"])
    said = quote.store_captured_evidence("agent_text", "I ran the tests and they pass.", {
        "agent_id": "worker-1", "role": "worker", "node_id": str(task["id"]), "time": "2026-12-01T10:00:00+00:00",
        "verbatim": "true"}, "worker-1")
    run = quote.store_captured_evidence("command_run", "ok 18 tests", {
        "command": "node --test", "cwd": "/w", "commit": "56207c2", "dirty": "false", "exit_code": "0",
        "output_sha256": "abc", "run_by": "worker-1", "started_at": "2026-12-01T10:00:00+00:00",
        "ended_at": "2026-12-01T10:00:05+00:00"}, "worker-1")
    finding = worker.add_content(task["id"], "The generator makes perfect mazes.", ["finding"])
    own_node = f"[{finding['reference_id']}:1-1]"

    def refused(write, *fragments):
        with pytest.raises(Invalid) as error:
            write()
        for fragment in fragments:
            assert fragment in str(error.value), (fragment, str(error.value))

    refused(lambda: worker.add_content(task["id"], f"As found {own_node}"), finding["reference_id"], "you wrote")
    refused(lambda: worker.add_content(task["id"], f"I said so {said['citation']}"), said["reference_id"],
            "your own words")
    refused(lambda: worker.replace_content(task["id"], finding["item"], f"Perfect mazes {own_node}"),
            finding["reference_id"])
    refused(lambda: worker.withdraw_content(task["id"], finding["item"], f"Wrong {said['citation']}"),
            said["reference_id"])
    assert worker.add_content(task["id"], f"Tests pass {run['citation']}")["element_id"] is None   # captured: OK

    # another agent may cite them; the planner may not cite its own element
    goal = planner.add_content(task["id"], "The worker reported the tests pass.", gsn_type="Goal")
    planner.add_content(task["id"], "The worker's report.", gsn_type="Solution", references=[said["citation"]],
                        under=goal["element_id"])
    own_goal = f"[{goal['reference_id']}:1-1]"
    refused(lambda: planner.add_content(task["id"], "The goal as written.", gsn_type="Solution",
                                        references=[own_goal], under=goal["element_id"]), goal["reference_id"])
    # admin override: the admin's writes are exempt
    admin.add_content(task["id"], "The goal as written.", gsn_type="Solution", references=[own_goal],
                      under=goal["element_id"])


def _brief_world(api, http):
    admin, project, reviewer = start(api, http, "Maze game", "A browser maze game for kids.")
    walk = chain(admin, reviewer, project, (("Done", "definition of done"), ("Plan", "high-level plan"),
                                            ("Walkthroughs", "walkthroughs")))
    task = passed_node(admin, reviewer, walk["id"], "Grid size", "module specs", "Decide the maze grid size.",
                       project["id"])
    other = passed_node(admin, reviewer, walk["id"], "Scoring", "module specs", "Decide scoring.", project["id"])
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    quote = api.with_token(admin.mint_quote_key("laptop")["token"]).store_user_exchange(
        "s-1", "Make it a ten by ten grid.", "How big should the maze be?", "2026-11-30T17:00:06+00:00")
    planner.add_content(task["id"], "The grid is 10x10", gsn_type="Goal", references=[quote["citation"]])
    worker_token = planner.assign(task["id"], "4b0c6a43-2f6e-4a39-9d36-9b1b8f3f6f10", "feat/grid")["worker_token"]
    return project, task, other, planner, api.with_token(worker_token), quote


def test_session_brief_route_and_task_session_start_prompt(api, http):
    """Build log #71/#72: the start prompt is ONLY a short brief: no guidance rule set, no JSON dump."""
    from planning_system.api_client import ClientSettings as Settings
    from planning_system.local_client.harness_adapters.fakes import FakeAiCliAdapter
    from planning_system.local_client.task_runner import TaskSessionLauncher, TaskStartRequest

    project, task, other, planner, worker, quote = _brief_world(api, http)
    brief = worker.brief(task["id"])
    assert (brief["node_id"], brief["role"]) == (task["id"], "worker")
    with pytest.raises(Forbidden):
        worker.brief(other["id"])                                   # a worker gets only its own task's brief
    with pytest.raises(Invalid):
        planner.brief(task["id"], "admin")

    planner_text = planner.brief(task["id"], "planner")["text"]
    assert f'of planning project {project["id"]}' in planner_text and 'working title: "Maze game"' in planner_text
    assert "1. What we're doing" in planner_text and "Module specs" in planner_text   # levels from shipped guidance
    assert quote["reference_id"] in planner_text and "Make it a ten by ten grid." in planner_text
    assert "Grid size is settled." in planner_text                                  # the node's goal statement

    adapter = FakeAiCliAdapter()
    request = TaskStartRequest(task["id"], "4b0c6a43-2f6e-4a39-9d36-9b1b8f3f6f10", "worker", "unused",
                               Path("/tmp/wt"), ())
    handle = TaskSessionLauncher(worker, adapter, Settings("http://testserver")).launch(request)
    import time
    deadline = time.monotonic() + 2
    while not handle.prompts and time.monotonic() < deadline:
        time.sleep(0.01)
    prompt = handle.prompts[0]
    guidance = worker.guidance("worker")["text"]
    assert prompt == f"{brief['text']}\n\n{guidance}"                # the brief FIRST, then the role guidance
    head = prompt.index(guidance)
    assert prompt.index(f'YOU ONLY DO THIS ONE JOB (grid size, task {task["id"]})') < head
    assert prompt.index(f"planning content add {task['id']} --text") < head
    assert "[G1 Goal] The grid is 10x10" in prompt and "Make it a ten by ten grid." in prompt
    assert "Decide the maze grid size." in prompt
    assert "A browser maze game for kids." in prompt                 # ancestors' summaries
    assert '"context_summary"' not in prompt and not prompt.lstrip().startswith("{")   # no JSON dump
    assert len(brief["text"].splitlines()) < 80
