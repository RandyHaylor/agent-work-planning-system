"""Build log #99, #124, the gate on adding a node. User 2026-11-28: "Other nodes can't be added until all previously
added nodes pass review. You can't build a pyramid of lies!!!!" User 2026-11-29 ("Draft, then submit"): "A node still
in draft blocks new nodes the same way a failed review does." Real api_client through the real app, in-memory
stores."""
import pytest

from planning_system.contract import Conflict, Forbidden, Invalid

from tests.planning_system.end_to_end.gsn_world import chain, decide_all, pass_all, start
from tests.planning_system.end_to_end.test_end_to_end_in_process import api, http  # noqa: F401  (fixtures)


def _world(api, http):
    admin, project, reviewer = start(api, http)
    parent = chain(admin, reviewer, project)
    task = admin.create_node(parent["id"], "cache lifetime", "build", "How long entries live.",
                             goal_statement="Cache entries expire on time.")
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    worker = api.with_token(planner.assign(task["id"], "worker-1")["worker_token"])
    user = api.with_token(admin.mint_quote_key("laptop")["token"]).store_user_exchange(
        "s-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:01+00:00")
    return admin, planner, worker, reviewer, project, parent, task, user["reference_id"]


def test_a_draft_node_blocks_new_nodes_until_it_is_submitted_and_passes(api, http):
    admin, planner, worker, reviewer, project, parent, task, user_id = _world(api, http)
    item = planner.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal", references=[f"[{user_id}:2-2]"])

    # draft: every way of adding a node is refused, naming the draft node
    for attempt in (lambda: planner.create_node(parent["id"], "cache sizing", "build", "How big."),
                    lambda: planner.create_node(parent["id"], "cache sizing", "build", "How big.", position=0),
                    lambda: admin.create_node(parent["id"], "cache sizing", "build", "How big."),
                    lambda: worker.create_supplementary_task(task["id"], "tech_spike", "TTL config", "Where?")):
        with pytest.raises(Conflict) as error:
            attempt()
        assert f"node {task['id']} is in draft" in str(error.value) and "planning nodes submit" in str(error.value)

    # submitted: pending reviews still block, naming them
    # (the parent's Goal, which relies on this node's Goal, is re-reviewed too: build log #134)
    [goal_review, element_review, parent_review] = planner.submit_node(task["id"])["review_ids"]
    with pytest.raises(Conflict) as error:
        planner.create_node(parent["id"], "cache sizing", "build", "How big.")
    assert element_review in str(error.value) and "pending" in str(error.value)

    # elements and proposals can still be added to existing nodes (that is how failures get fixed)
    assert worker.add_content(task["id"], f"Report: TTL set [{user_id}:2-2]")["element_id"] is None

    # failed: still refused, with the reason and how to fix it
    decide_all(reviewer, project["id"], lambda p: (p["element_id"] != "G1", "quote does not say entries", []))
    with pytest.raises(Conflict) as error:
        planner.create_node(parent["id"], "cache sizing", "build", "How big.")
    message = str(error.value)
    assert element_review in message and "failed" in message and "quote does not say entries" in message
    assert "line up" in message

    # fixed (the author replaces it: a draft again), resubmitted and passed: nodes can be added again
    planner.replace_content(task["id"], item["item"], "Use 72 hours")
    with pytest.raises(Conflict):
        planner.create_node(parent["id"], "cache sizing", "build", "How big.")
    planner.submit_node(task["id"])
    pass_all(reviewer, project["id"])
    assert planner.create_node(parent["id"], "cache sizing", "build", "How big.")["title"] == "cache sizing"


def test_review_tasks_and_other_projects_are_not_gated(api, http):
    admin, planner, worker, reviewer, project, parent, task, user_id = _world(api, http)
    # a review task can always be added: it is how pending reviews get done
    assert planner.create_node(parent["id"], "second review", "build", "Review claims.", labels=["review"])
    other = admin.create_project("Other service", "Another project.")
    admin.update_node(other["id"], goal_statement="We build another service.")
    with pytest.raises(Conflict):                      # the other project's own root is a draft until submitted
        admin.create_node(other["id"], "Plan", "high-level plan", "Plan it.")


def test_a_withdrawn_elements_failed_review_no_longer_gates(api, http):
    admin, planner, worker, reviewer, project, parent, task, user_id = _world(api, http)
    item = planner.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal", references=[f"[{user_id}:2-2]"])
    planner.submit_node(task["id"])
    decide_all(reviewer, project["id"], lambda p: (p["element_id"] != "G1", "quote does not say entries", []))
    planner.withdraw_content(task["id"], item["item"], "Wrong item, dropped", ["note"],
                             gsn_type="Justification")
    planner.submit_node(task["id"])                    # the note is a new element: submit it too
    pass_all(reviewer, project["id"])
    assert planner.create_node(parent["id"], "cache sizing", "build", "How big.")["title"] == "cache sizing"


def test_the_goal_statement_is_required_to_submit(api, http):
    admin, planner, worker, reviewer, project, parent, task, user_id = _world(api, http)
    planner.update_node(task["id"], goal_statement="")
    with pytest.raises(Invalid) as error:
        planner.submit_node(task["id"])
    assert "no goal statement" in str(error.value)
    with pytest.raises(Forbidden):                     # workers never submit (nor edit their task node)
        worker.submit_node(task["id"])
