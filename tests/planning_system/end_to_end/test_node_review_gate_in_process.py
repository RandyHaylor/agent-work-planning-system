"""Build log #99, the review gate on adding a node (inventory row G). User 2026-11-28: "When a node is written, it is
then immediately reviewed. Other nodes can't be added until all previously added nodes pass review. You can't build a
pyramid of lies!!!!" Real api_client through the real app, in-memory stores."""
import pytest

from planning_system.contract import Conflict

from tests.planning_system.end_to_end.test_end_to_end_in_process import (  # noqa: F401  (api, http: fixtures)
    ADMIN_PASSWORD, Reviews, _decide_all, api, http)


def _world(api, http):
    admin = api.with_token(api.start_admin_session(ADMIN_PASSWORD)["token"])
    project = admin.create_project("Cache service", "We are building a caching service.")
    parent = project
    for title, level in (("Plan", "high-level plan"), ("Design", "design"), ("Modules", "module specs")):
        parent = admin.create_node(parent["id"], title, level, f"{title} for the cache.")
    task = admin.create_node(parent["id"], "cache lifetime", "build", "How long entries live.")
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    review_task = planner.create_node(parent["id"], "citation review", "build", "Review claims.", labels=["review"])
    reviewer = Reviews(http, planner.assign(review_task["id"], "reviewer-1", "main")["worker_token"])
    planner.set_state(review_task["id"], "in_progress")
    worker = api.with_token(planner.assign(task["id"], "worker-1")["worker_token"])
    user = api.with_token(admin.mint_quote_key("laptop")["token"]).store_user_exchange(
        "s-1", "Use 72 hours.", "How long should entries live?")
    return admin, planner, worker, reviewer, project, parent, task, user["reference_id"]


def test_no_new_node_while_an_earlier_planning_item_is_pending_or_failed(api, http):
    admin, planner, worker, reviewer, project, parent, task, user_id = _world(api, http)
    item = planner.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    review_id = item["review"]["id"]

    # pending: every way of adding a node is refused, naming the review
    with pytest.raises(Conflict) as error:
        planner.create_node(parent["id"], "cache sizing", "build", "How big.")
    assert review_id in str(error.value) and "pending" in str(error.value)
    with pytest.raises(Conflict):
        planner.create_node(parent["id"], "cache sizing", "build", "How big.", position=0)       # insert before
    with pytest.raises(Conflict):
        admin.create_node(parent["id"], "cache sizing", "build", "How big.")
    with pytest.raises(Conflict):
        worker.create_supplementary_task(task["id"], "tech_spike", "TTL config", "Where is TTL set?")

    # content can still be added to existing nodes (that is how failures get fixed)
    assert worker.add_content(task["id"], f"Report: TTL set [{user_id}:2-2]", ["requirement"])["review"] is None

    # failed: still refused, with the reason and how to fix it
    _decide_all(reviewer, project["id"], lambda p: (False, "quote does not say entries", []))
    with pytest.raises(Conflict) as error:
        planner.create_node(parent["id"], "cache sizing", "build", "How big.")
    message = str(error.value)
    assert review_id in message and "failed" in message and "quote does not say entries" in message
    assert "line up" in message

    # fixed (the author replaces it) and passed: nodes can be added again
    planner.replace_content(task["id"], item["reference_id"], f"Use 72 hours [{user_id}:2-2]")
    _decide_all(reviewer, project["id"], lambda p: (True, "quote states it", []))
    assert planner.create_node(parent["id"], "cache sizing", "build", "How big.")["title"] == "cache sizing"


def test_standing_review_tasks_and_other_projects_are_not_gated(api, http):
    admin, planner, worker, reviewer, project, parent, task, user_id = _world(api, http)
    planner.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    # a review task can always be added: it is how pending reviews get done
    assert planner.create_node(parent["id"], "second review", "build", "Review claims.", labels=["review"])
    other = admin.create_project("Other service", "Another project.")
    assert admin.create_node(other["id"], "Plan", "high-level plan", "Plan it.")


def test_a_withdrawn_items_failed_review_no_longer_gates(api, http):
    admin, planner, worker, reviewer, project, parent, task, user_id = _world(api, http)
    item = planner.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    _decide_all(reviewer, project["id"], lambda p: (False, "quote does not say entries", []))
    planner.withdraw_content(task["id"], item["reference_id"], "Wrong item, dropped", ["note"])
    _decide_all(reviewer, project["id"], lambda p: (True, "ok", []))
    assert planner.create_node(parent["id"], "cache sizing", "build", "How big.")["title"] == "cache sizing"
