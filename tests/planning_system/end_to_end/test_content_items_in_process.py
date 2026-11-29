"""Build log #86: content items keep their author; only the author (or admin, for repair) replaces one;
`content list`; item status open -> resolved / withdrawn. Real api_client through the real app, in-memory stores."""
import pytest

from planning_system.contract import Forbidden, Invalid

from tests.planning_system.end_to_end.test_end_to_end_in_process import (  # noqa: F401  (api, http: fixtures)
    ADMIN_PASSWORD, Reviews, _decide_all, api, http)


def _world(api):
    admin = api.with_token(api.start_admin_session(ADMIN_PASSWORD)["token"])
    project = admin.create_project("Cache service", "We are building a caching service.")
    parent = project
    for title, level in (("Plan", "high-level plan"), ("Design", "design"), ("Modules", "module specs")):
        parent = admin.create_node(parent["id"], title, level, f"{title} for the cache.")
    task = admin.create_node(parent["id"], "cache lifetime", "build", "How long entries live.")
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    worker = api.with_token(planner.assign(task["id"], "worker-1", "feat/ttl")["worker_token"])
    user = api.with_token(admin.mint_quote_key("laptop")["token"]).store_user_exchange(
        "s-1", "Use 72 hours.", "How long should entries live?")
    return admin, planner, worker, project, task, user["reference_id"]


def test_assign_without_a_branch_gives_the_task_its_own_branch_named_in_the_worker_brief(api):
    """Build log #86 (6)."""
    admin, planner, worker, project, task, user_id = _world(api)
    sizing = admin.create_node(task["parent_id"], "Cache sizing", "build", "How big.")
    assignment = planner.assign(sizing["id"], "worker-2")
    branch = f"task/{sizing['id']}-cache-sizing"
    assert assignment["node"]["branch"] == branch
    text = api.with_token(assignment["worker_token"]).brief(sizing["id"])["text"]
    assert f"Work on branch {branch} (create it from main if it doesn't exist) and commit there; don't merge." in text
    assert planner.get_node(task["id"])["branch"] == "feat/ttl"         # an explicit --branch still works


def test_reviews_are_by_author_planner_and_admin_items_only(api, http):
    """Build log #95: only items written by a planner or admin are claim-reviewed (any node); a worker's turn-in
    opens no review (the planner evaluates it)."""
    admin, planner, worker, project, task, user_id = _world(api)
    turn_in = worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    assert turn_in["review"] is None and "not claim-reviewed" in turn_in["message"]
    replaced = worker.replace_content(task["id"], turn_in["reference_id"], f"Entries live 72h [{user_id}:2-2]")
    assert replaced["review"] is None
    by_planner = planner.add_content(task["id"], f"Planner: entries live 72 hours [{user_id}:2-2]", ["requirement"])
    by_admin = admin.add_content(task["id"], f"Admin: entries live 72 hours [{user_id}:2-2]", ["requirement"])
    assert by_planner["review"]["status"] == "pending" and by_admin["review"]["status"] == "pending"
    reviewed = {r["content_reference_id"] for r in planner.list_reviews(project["id"])
                if r["target_kind"] == "content"}
    assert reviewed == {by_planner["reference_id"], by_admin["reference_id"]}


def test_reviews_never_block_setting_a_node_done(api, http):
    """Build log #98: the done gate is cut; a pending or failed review doesn't stop "done"."""
    admin, planner, worker, project, task, user_id = _world(api)
    review_task = planner.create_node(task["parent_id"], "citation review", "build", "Review claims.",
                                      labels=["review"])
    reviewer = Reviews(http, planner.assign(review_task["id"], "reviewer-1", "main")["worker_token"])
    planner.set_state(review_task["id"], "in_progress")
    planner.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    _decide_all(reviewer, project["id"], lambda p: (False, "quote does not say entries", []))
    assert planner.set_state(task["id"], "done")["state"] == "done"


def test_only_the_author_replaces_an_item_admin_may_repair(api):
    admin, planner, worker, project, task, user_id = _world(api)
    report = worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    with pytest.raises(Forbidden) as error:
        planner.replace_content(task["id"], report["reference_id"], f"Use 72 hours [{user_id}:2-2]")
    assert "written by worker-1" in str(error.value) and "add your own note" in str(error.value)
    mine = worker.replace_content(task["id"], report["reference_id"], f"Entries live 72h [{user_id}:2-2]")
    assert mine["review"] is None                                       # a worker turn-in (build log #95)
    repaired = admin.replace_content(task["id"], mine["reference_id"], f"Entries live 72 hours [{user_id}:2-2]")
    assert repaired["review"]["status"] == "pending"
    # the planner adds its own note instead
    note = planner.add_content(task["id"], f"Planner note: 72 hours confirmed [{user_id}:2-2]", ["requirement"])
    assert note["review"]["status"] == "pending"


def test_content_list_shows_each_item_with_author_and_latest_review(api, http):
    admin, planner, worker, project, task, user_id = _world(api)
    other = admin.create_node(task["parent_id"], "cache sizing", "build", "How big.")   # before any review (#99)
    report = worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    todo = planner.add_content(task["id"], "ASK USER: max entry size", ["open_items"])
    items = worker.content_list(task["id"])
    assert [(i["reference_id"], i["text"], i["tags"], i["author"]) for i in items] == [
        (report["reference_id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"], "worker-1"),
        (todo["reference_id"], "ASK USER: max entry size", ["open_items"], "planner-1")]
    assert items[0]["review"] is None                                  # a worker turn-in (build log #95)
    assert items[1]["review"] is None                                  # open items are not reviewed
    note = planner.add_content(task["id"], f"Planner: 72 hours [{user_id}:2-2]", ["requirement"])
    assert planner.content_list(task["id"])[2]["review"] == {"id": note["review"]["id"], "status": "pending",
                                                             "reason": ""}
    # a replace shows the new item with its new review
    mine = planner.replace_content(task["id"], note["reference_id"], f"Planner: 72h [{user_id}:2-2]")
    [_, _, last] = planner.content_list(task["id"])
    assert (last["reference_id"], last["review"]["id"]) == (mine["reference_id"], mine["review"]["id"])
    with pytest.raises(Forbidden):
        worker.content_list(other["id"])                                # read permission as for the node


def test_item_status_resolve_and_withdraw_skip_open_items(api, http):
    admin, planner, worker, project, task, user_id = _world(api)
    review_task = planner.create_node(task["parent_id"], "citation review", "build", "Review claims.",
                                      labels=["review"])
    reviewer = Reviews(http, planner.assign(review_task["id"], "reviewer-1", "main")["worker_token"])
    planner.set_state(review_task["id"], "in_progress")
    report = planner.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    todo = planner.add_content(task["id"], "ASK USER: how long should entries live?", ["open_items"])
    _decide_all(reviewer, project["id"], lambda p: (p["kind"] != "content", "quote does not say entries", []))
    assert [i["reference_id"] for i in planner.open_items(project["id"])] == [todo["reference_id"]]

    # resolve: the note is required and cited like any content (the user's answer -> decision)
    with pytest.raises(Invalid):
        planner.resolve_content(task["id"], todo["reference_id"], "", ["note"])
    with pytest.raises(Invalid):
        planner.resolve_content(task["id"], todo["reference_id"], "Answered: 72 hours", ["decision"])  # no quote
    resolved = planner.resolve_content(task["id"], todo["reference_id"], f"Answered: 72 hours [{user_id}:2-2]",
                                       ["decision"])
    assert resolved["item"]["status"] == "resolved" and resolved["note"]["review"]["status"] == "pending"
    assert planner.open_items(project["id"]) == []
    with pytest.raises(Invalid):
        planner.resolve_content(task["id"], todo["reference_id"], "again", ["note"])  # already resolved

    # withdraw: the author or a planner; not another agent
    mine = planner.add_content(task["id"], "Planner note: check eviction later", ["note"])
    with pytest.raises(Forbidden):
        worker.withdraw_content(task["id"], mine["reference_id"], "not needed", ["note"])
    planner.withdraw_content(task["id"], report["reference_id"], "Superseded by the decision", ["note"])
    statuses = {i["reference_id"]: (i["status"], i["status_note"]) for i in worker.content_list(task["id"])}
    assert statuses[todo["reference_id"]] == ("resolved", resolved["note"]["reference_id"])
    assert statuses[report["reference_id"]][0] == "withdrawn" and statuses[mine["reference_id"]] == ("open", None)
