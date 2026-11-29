"""Build log #106: a node's assurance case, modelled on GSN, through the real api_client and app (in-memory stores).
The planner builds the argument; every element is reviewed; a failed or pending element blocks new nodes like any
review; fixing it unblocks; a worker can't edit the case; core GSN rules come back as 422."""
import pytest

from planning_system.contract import Conflict, Forbidden, Invalid, NotFound

from tests.planning_system.end_to_end.test_content_items_in_process import _world
from tests.planning_system.end_to_end.test_end_to_end_in_process import (  # noqa: F401  (api, http: fixtures)
    Reviews, _decide_all, api, http)


def _reviewer(planner, http, task):
    review_task = planner.create_node(task["parent_id"], "case review", "build", "Review the case.",
                                      labels=["review"])
    reviewer = Reviews(http, planner.assign(review_task["id"], "reviewer-1", "main")["worker_token"])
    planner.set_state(review_task["id"], "in_progress")
    return reviewer


def test_planner_builds_a_case_every_element_is_reviewed_and_gates_new_nodes(api, http):
    admin, planner, worker, project, task, user_id = _world(api)
    reviewer = _reviewer(planner, http, task)
    view = planner.case_add(task["id"], "Goal", "Entries live 72 hours")
    assert view["model"].startswith("GSN (Goal Structuring Notation), GSN Community Standard v3")
    [goal] = view["elements"]
    assert (goal["id"], goal["type"], goal["review"]["status"]) == ("G1", "Goal", "pending")
    view = planner.case_add(task["id"], "Solution", "The user's answer", references=[f"[{user_id}:2-2]"],
                            supports="G1")
    assert [e["id"] for e in view["elements"]] == ["G1", "Sn1"]
    [quote] = view["elements"][1]["references"]          # stored inline, read with the quote loaded
    assert quote == {"reference": {"source": f"urn:planning:reference:{user_id}",
                                   "selector": {"type": "FragmentSelector", "value": "line=1,2",
                                                "conformsTo": "http://tools.ietf.org/rfc/rfc5147"}},
                     "label": f"[{user_id}:2-2]", "current": True, "quote": "Use 72 hours."}
    assert view["elements"][0]["supported_by"] == ["Sn1"]

    # pending element reviews hold back new nodes
    with pytest.raises(Conflict) as error:
        planner.create_node(task["parent_id"], "cache sizing", "build", "How big.")
    assert "case element" in str(error.value)

    # the reviewer fails the goal (wrong GSN type), passes the solution
    decided = _decide_all(reviewer, project["id"], lambda p: (
        p["element_id"] != "G1", "wrong GSN type: Goal should be Context", []))
    assert {p["kind"] for p in decided} == {"case_element"}
    goal_packet = next(p for p in decided if p["element_id"] == "G1")
    assert goal_packet["element_type"] == "Goal" and goal_packet["citations"][0]["quoted_text"] == "Use 72 hours."
    with pytest.raises(Conflict):
        planner.create_node(task["parent_id"], "cache sizing", "build", "How big.")
    statuses = {e["id"]: e["review"]["status"] for e in planner.case_show(task["id"])["elements"]}
    assert statuses == {"G1": "failed", "Sn1": "passed"}

    # fix: update the element, it is reviewed again and passes; new nodes are allowed again
    planner.case_update(task["id"], "G1", statement="Entries live for 72 hours")
    _decide_all(reviewer, project["id"], lambda p: (True, "all 1 sentences supported", []))
    assert planner.create_node(task["parent_id"], "cache sizing", "build", "How big.")["title"] == "cache sizing"


def test_only_the_planner_or_admin_edits_the_case_anyone_reading_the_node_reads_it(api):
    admin, planner, worker, project, task, user_id = _world(api)
    with pytest.raises(Forbidden):
        worker.case_add(task["id"], "Goal", "I decide")
    admin.case_add(task["id"], "Goal", "Entries live 72 hours")
    assert [e["id"] for e in worker.case_show(task["id"])["elements"]] == ["G1"]


def test_gsn_structure_and_citations_are_checked_on_write(api):
    admin, planner, worker, project, task, user_id = _world(api)
    planner.case_add(task["id"], "Goal", "Entries live 72 hours")
    planner.case_add(task["id"], "Context", "Phones without network", in_context_of="G1")
    with pytest.raises(Invalid) as error:
        planner.case_link(task["id"], "C1", "G1", "SupportedBy")
    assert "GSN does not permit" in str(error.value)
    with pytest.raises(Invalid):
        planner.case_add(task["id"], "Solution", "evidence", references=["not a citation"])
    with pytest.raises(Invalid):
        planner.case_add(task["id"], "Solution", "evidence", references=[f"[{user_id}:2-9]"])   # out of range
    with pytest.raises(Invalid):
        planner.case_add(task["id"], "Solution", "evidence", references=[{"source": "https://example.org/x"}])
    with pytest.raises(Invalid):
        planner.case_add(task["id"], "Solution", "evidence")                                # GSN: needs evidence
    with pytest.raises(Invalid):
        planner.case_add(task["id"], "Goal", f"Entries live 72 hours [{user_id}:2-2]")      # quotes are references
    json_ref = {"source": f"urn:planning:reference:{user_id}",
                "selector": {"type": "FragmentSelector", "value": "line=1,2"}}
    planner.case_add(task["id"], "Goal", "Entries live 72 hours", references=[json_ref])
    with pytest.raises(Invalid):
        planner.case_add(task["id"], "Claim", "not a GSN type")
    with pytest.raises(NotFound):
        planner.case_update(task["id"], "G9", statement="x")
    assert planner.case_show(task["id"])["elements"][1]["type"] == "Context"


def test_a_new_user_quote_cited_in_the_case_gets_the_all_quotes_check(api):
    admin, planner, worker, project, task, user_id = _world(api)
    planner.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]")
    newer = api.with_token(admin.mint_quote_key("laptop-2")["token"]).store_user_exchange(
        "s-2", "Make it 24 hours.", "Still 72 hours?")
    planner.case_add(task["id"], "Goal", "Entries live 24 hours")
    planner.case_add(task["id"], "Solution", "The user's newer answer", references=[newer["citation"]],
                     supports="G1")
    checks = [r for r in planner.list_reviews(project["id"]) if r["target_kind"] == "quote_check"]
    assert [r["against_reference_id"] for r in checks] == [newer["reference_id"]]
