"""Build log #86, #124: content items keep their author; only the author (or admin, for repair) replaces one; a
planner's or admin's item is a GSN element (with a type), a worker's is a proposal; `content list`; item status open ->
resolved / withdrawn. Real api_client through the real app, in-memory stores."""
import pytest

from planning_system.contract import Forbidden, Invalid

from tests.planning_system.end_to_end.gsn_world import chain, decide_all, pass_all, start
from tests.planning_system.end_to_end.test_end_to_end_in_process import api, http  # noqa: F401  (fixtures)


def _world(api, http):
    admin, project, reviewer = start(api, http)
    modules = chain(admin, reviewer, project)
    task = admin.create_node(modules["id"], "cache lifetime", "build", "How long entries live.",
                             goal_statement="Cache entries expire on time.")
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    worker = api.with_token(planner.assign(task["id"], "worker-1", "feat/ttl")["worker_token"])
    user = api.with_token(admin.mint_quote_key("laptop")["token"]).store_user_exchange(
        "s-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:01+00:00")
    return admin, planner, worker, reviewer, project, modules, task, user["reference_id"]


def test_assign_without_a_branch_gives_the_task_its_own_branch_named_in_the_worker_brief(api, http):
    """Build log #86 (6)."""
    admin, planner, worker, reviewer, project, modules, task, user_id = _world(api, http)
    admin.submit_node(task["id"])
    pass_all(reviewer, project["id"])
    sizing = admin.create_node(modules["id"], "Cache sizing", "build", "How big.")
    assignment = planner.assign(sizing["id"], "worker-2")
    branch = f"task/{sizing['id']}-cache-sizing"
    assert assignment["node"]["branch"] == branch
    text = api.with_token(assignment["worker_token"]).brief(sizing["id"])["text"]
    assert f"Work on branch {branch} (create it from main if it doesn't exist) and commit there; don't merge." in text
    assert planner.get_node(task["id"])["branch"] == "feat/ttl"         # an explicit --branch still works


def test_planner_and_admin_write_typed_elements_workers_write_proposals(api, http):
    """User 2026-11-29: "workers write proposals, and the planner or admin updates the real nodes"."""
    admin, planner, worker, reviewer, project, modules, task, user_id = _world(api, http)
    proposal = worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    assert proposal["element_id"] is None and "proposal" in proposal["message"]
    with pytest.raises(Forbidden):
        worker.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal")
    with pytest.raises(Invalid):                       # a planner's item is an element: it needs its type
        planner.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]")
    by_planner = planner.add_content(task["id"], "Planner: entries live 72 hours", gsn_type="Goal",
                                     references=[f"[{user_id}:2-2]"])
    by_admin = admin.add_content(task["id"], "Admin: phones are offline", gsn_type="Context")
    assert (by_planner["element_id"], by_admin["element_id"]) == ("G1", "C1")
    with pytest.raises(Invalid):                       # quotes are references, never inline in an element's text
        planner.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", gsn_type="Goal")
    planner.submit_node(task["id"])
    reviewed = {r["content_reference_id"] for r in planner.list_reviews(project["id"], "pending")}
    assert reviewed == {f"{project['id']}#N{task['id']}", f"{project['id']}#G1", f"{project['id']}#C1",
                        f"{project['id']}#N{modules['id']}"}   # the parent's Goal relies on the task's (#134)


def test_reviews_never_block_setting_a_node_done(api, http):
    """Marking a node done is never blocked by reviews, pending or failed."""
    admin, planner, worker, reviewer, project, modules, task, user_id = _world(api, http)
    planner.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal", references=[f"[{user_id}:2-2]"])
    planner.submit_node(task["id"])
    decide_all(reviewer, project["id"], lambda p: (False, "quote does not say entries", []))
    assert planner.set_state(task["id"], "done")["state"] == "done"


def test_only_the_author_replaces_an_item_admin_may_repair(api, http):
    admin, planner, worker, reviewer, project, modules, task, user_id = _world(api, http)
    report = worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    with pytest.raises(Forbidden) as error:
        planner.replace_content(task["id"], report["item"], f"Use 72 hours [{user_id}:2-2]")
    assert "written by worker-1" in str(error.value) and "add your own note" in str(error.value)
    mine = worker.replace_content(task["id"], report["item"], f"Entries live 72h [{user_id}:2-2]")
    assert mine["element_id"] is None                                   # a proposal stays a proposal
    with pytest.raises(Invalid):
        worker.replace_content(task["id"], mine["item"], "Entries live 72h", gsn_type="Goal")
    repaired = admin.replace_content(task["id"], mine["item"], f"Entries live 72 hours [{user_id}:2-2]")
    assert repaired["element_id"] is None
    # the planner writes the real element from the proposal
    element = planner.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal",
                                  references=[f"[{user_id}:2-2]"])
    retyped = planner.replace_content(task["id"], element["item"], "Entries live 72 hours",
                                      gsn_type="Context")
    assert (retyped["element_id"], retyped["gsn_type"]) == ("C1", "Context")   # the prefix follows the type (#143)
    reworded = planner.replace_content(task["id"], retyped["item"], "Entries live 72 hours, always")
    assert reworded["element_id"] == "C1"                                       # same type: the id stays


def test_content_list_shows_each_item_with_author_gsn_fields_and_review(api, http):
    admin, planner, worker, reviewer, project, modules, task, user_id = _world(api, http)
    report = worker.add_content(task["id"], f"Entries live 72 hours [{user_id}:2-2]", ["requirement"])
    goal = planner.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal")
    planner.add_content(task["id"], "The user's answer", gsn_type="Solution", references=[f"[{user_id}:2-2]"],
                        under="G1")
    items = worker.content_list(task["id"])
    assert [(i["reference_id"], i["author"], i["element_id"], i["gsn_type"], i["under"]) for i in items] == [
        (report["reference_id"], "worker-1", None, None, None),
        (goal["reference_id"], "planner-1", "G1", "Goal", None),
        (items[2]["reference_id"], "planner-1", "Sn1", "Solution", "G1")]
    assert items[0]["review"] is None                                  # a proposal is not claim-reviewed
    assert items[1]["review"] == {"status": "unreviewed", "review_id": None, "reason": "", "draft": True}
    assert items[2]["references"][0]["source"] == f"urn:planning:reference:{user_id}"
    planner.submit_node(task["id"])
    assert planner.content_list(task["id"])[1]["review"]["status"] == "pending"
    assert planner.content_list(task["id"])[1]["review"]["draft"] is False


def test_item_status_resolve_and_withdraw(api, http):
    admin, planner, worker, reviewer, project, modules, task, user_id = _world(api, http)
    element = planner.add_content(task["id"], "Entries live 72 hours", gsn_type="Goal",
                                  references=[f"[{user_id}:2-2]"])
    planner.submit_node(task["id"])
    decide_all(reviewer, project["id"], lambda p: (p["element_id"] != "G1", "quote does not say entries", []))

    # the note is required, and a planner's note is an element (with its type)
    with pytest.raises(Invalid):
        planner.withdraw_content(task["id"], element["item"], "", ["note"], gsn_type="Justification")
    with pytest.raises(Invalid):
        planner.withdraw_content(task["id"], element["item"], "Wrong item, dropped", ["note"])
    closed = planner.withdraw_content(task["id"], element["item"], "Wrong item, dropped", ["note"],
                                      gsn_type="Justification")
    assert closed["item"]["status"] == "withdrawn" and closed["note"]["element_id"] == "J1"
    with pytest.raises(Invalid):                                       # already closed
        planner.resolve_content(task["id"], element["item"], "again", gsn_type="Justification")
    # a closed element leaves the argument and its failed review no longer gates
    assert "G1" not in {e["id"] for e in planner.argument_show(project["id"])["elements"]}
    assert [r["status"] for r in planner.list_reviews(project["id"], "failed")] == []

    # the author or a planner closes an item; not another agent
    proposal = worker.add_content(task["id"], "TTL set in config.yaml")
    other = planner.add_content(task["id"], "Phones are offline", gsn_type="Context")
    with pytest.raises(Forbidden):
        worker.withdraw_content(task["id"], other["item"], "not needed", ["note"])
    resolved = worker.resolve_content(task["id"], proposal["item"], "Planner took it over")
    assert resolved["note"]["element_id"] is None                      # a worker's note is a proposal
    statuses = {i["reference_id"]: (i["status"], i["status_note"]) for i in worker.content_list(task["id"])}
    assert statuses[proposal["reference_id"]] == ("resolved", resolved["note"]["reference_id"])
    assert statuses[other["reference_id"]] == ("open", None)
