"""Build log #86: content items keep their author; only the author (or admin, for repair) replaces one;
`content list`; item status open -> resolved / withdrawn. Real api_client through the real app, in-memory stores."""
import pytest

from planning_system.contract import Forbidden

from tests.planning_system.end_to_end.test_end_to_end_in_process import ADMIN_PASSWORD, api, http  # noqa: F401  (fixtures)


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


def test_only_the_author_replaces_an_item_admin_may_repair(api):
    admin, planner, worker, project, task, user_id = _world(api)
    report = worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    with pytest.raises(Forbidden) as error:
        planner.replace_content(task["id"], report["reference_id"], f"Use 72 hours [{user_id}:2-2]")
    assert "written by worker-1" in str(error.value) and "add your own note" in str(error.value)
    mine = worker.replace_content(task["id"], report["reference_id"], f"Entries live 72h [{user_id}:2-2]")
    assert mine["review"]["status"] == "pending"
    repaired = admin.replace_content(task["id"], mine["reference_id"], f"Entries live 72 hours [{user_id}:2-2]")
    assert repaired["review"]["status"] == "pending"
    # the planner adds its own note instead
    note = planner.add_content(task["id"], f"Planner note: 72 hours confirmed [{user_id}:2-2]", ["requirement"])
    assert note["review"]["status"] == "pending"


def test_content_list_shows_each_item_with_author_and_latest_review(api, http):
    admin, planner, worker, project, task, user_id = _world(api)
    report = worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    todo = planner.add_content(task["id"], "ASK USER: max entry size", ["open_items"])
    items = worker.content_list(task["id"])
    assert [(i["reference_id"], i["text"], i["tags"], i["author"]) for i in items] == [
        (report["reference_id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"], "worker-1"),
        (todo["reference_id"], "ASK USER: max entry size", ["open_items"], "planner-1")]
    assert items[0]["review"] == {"id": report["review"]["id"], "status": "pending", "reason": ""}
    assert items[1]["review"] is None                                  # open items are not reviewed
    # a replace shows the new item with its new review
    mine = worker.replace_content(task["id"], report["reference_id"], f"Entries live 72h [{user_id}:2-2]")
    [first, _] = planner.content_list(task["id"])
    assert (first["reference_id"], first["review"]["id"]) == (mine["reference_id"], mine["review"]["id"])
    other = admin.create_node(task["parent_id"], "cache sizing", "build", "How big.")
    with pytest.raises(Forbidden):
        worker.content_list(other["id"])                                # read permission as for the node
