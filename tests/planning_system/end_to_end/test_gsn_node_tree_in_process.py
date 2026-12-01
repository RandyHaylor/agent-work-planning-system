"""The node tree IS the GSN argument (planning/GSN-as-node-tree.md, build log #124), through the real api_client and
app (in-memory stores): every node is a Goal and supports its parent; level 5 may branch through a Strategy; a spike's
findings support something only through an explicit link; an escalation that disputes an element is a Challenge; an
abandoned node is Defeated; undeveloped is a state; `argument show` loads every element's quotes."""
import pytest

from planning_system.contract import Conflict, Forbidden, Invalid

from tests.planning_system.end_to_end.gsn_world import chain, pass_all, passed_node, start
from tests.planning_system.end_to_end.test_end_to_end_in_process import api, http  # noqa: F401  (fixtures)


def _links(view, kind):
    return {(e["id"], target) for e in view["elements"] for target in e[kind]}


def test_the_whole_project_is_one_argument(api, http):
    admin, project, reviewer = start(api, http)
    walk = chain(admin, reviewer, project, (("Done", "definition of done"), ("Plan", "high-level plan"),
                                            ("Walk", "walkthroughs")))
    pid = project["id"]
    user = api.with_token(admin.mint_quote_key("laptop")["token"]).store_user_exchange(
        "s-1", "One module per screen.", "How do we split it?")

    # level 5 branching through a Strategy on the level-4 node
    admin.add_content(walk["id"], "Argue over each module", gsn_type="Strategy")
    admin.add_content(walk["id"], "The user split it by screen", gsn_type="Solution", references=[user["citation"]])
    admin.submit_node(walk["id"])
    pass_all(reviewer, pid)
    module_a = passed_node(admin, reviewer, walk["id"], "Module A", "module specs", "Screen A.", pid)
    module_b = passed_node(admin, reviewer, walk["id"], "Module B", "module specs", "Screen B.", pid)
    for module in (module_a, module_b):
        admin.argument_link(pid, "S1", f"N{module['id']}", "SupportedBy")

    view = admin.argument_show(pid)
    assert view["model"].startswith("GSN (Goal Structuring Notation), GSN Community Standard v3")
    supported = _links(view, "supported_by")
    chain_ids = [f"N{n['id']}" for n in [project] + admin.ancestors(walk["id"])[1:] + [walk]]
    assert set(zip(chain_ids, chain_ids[1:])) <= supported                       # levels 1-4: a plain chain
    assert {(f"N{walk['id']}", "S1"), ("S1", f"N{module_a['id']}"), ("S1", f"N{module_b['id']}")} <= supported
    assert (f"N{walk['id']}", f"N{module_a['id']}") not in supported             # through the Strategy only
    by_id = {e["id"]: e for e in view["elements"]}
    assert by_id[f"N{module_a['id']}"]["undeveloped"] and not by_id["S1"]["undeveloped"]
    [quote] = by_id["Sn1"]["references"]
    assert (quote["quote"], quote["current"], quote["label"]) == ("One module per screen.", True, user["citation"])
    assert by_id["Sn1"]["review"] == {"status": "passed", "review_id": by_id["Sn1"]["review"]["review_id"],
                                      "reason": "supported", "draft": False}
    assert {(link["relationship"], link["target"]) for link in view["links"]} == {
        ("SupportedBy", f"N{module_a['id']}"), ("SupportedBy", f"N{module_b['id']}")}

    # GSN rules hold for hand links too
    with pytest.raises(Invalid):
        admin.argument_link(pid, "Sn1", f"N{module_a['id']}", "SupportedBy")    # a Solution supports nothing

    # a spike supports nothing until linked; an escalation that disputes an element is a Challenge
    planner = api.with_token(admin.mint_credential("planner", pid, None, "planner-1")["token"])
    worker = api.with_token(planner.assign(module_a["id"], "worker-1")["worker_token"])
    spike = worker.create_supplementary_task(module_a["id"], "tech_spike", "Screen size", "Which sizes?")
    with pytest.raises(Conflict):                                                # the spike is a draft
        worker.create_supplementary_task(module_a["id"], "requirement_request", "Split", "Disagree")
    planner.update_node(spike["id"], goal_statement="Screens are at least 320 pixels wide.")
    planner.add_content(spike["id"], "The user said one module per screen", gsn_type="Solution",
                        references=[user["citation"]])
    planner.submit_node(spike["id"])
    pass_all(reviewer, pid)
    view = admin.argument_show(pid)
    assert not any(target == f"N{spike['id']}" for _, target in _links(view, "supported_by"))
    planner.argument_link(pid, f"N{module_a['id']}", "Sn2", "SupportedBy")
    assert (f"N{module_a['id']}", "Sn2") in _links(admin.argument_show(pid), "supported_by")

    dispute = worker.create_supplementary_task(module_a["id"], "requirement_request", "Split", "Screens differ",
                                               "One module per screen is wrong for tablets.", "S1")
    assert (f"N{dispute['id']}", "S1") in _links(admin.argument_show(pid), "challenges")

    # an abandoned node is Defeated
    planner.set_state(module_b["id"], "abandoned")
    assert {e["id"]: e for e in admin.argument_show(pid)["elements"]}[f"N{module_b['id']}"]["defeated"]


def test_a_worker_raised_spike_blocks_new_nodes_until_submitted_and_passed(api, http):
    """User 2026-11-29 (build log #131): "Yes and that also means review pass required too"."""
    admin, project, reviewer = start(api, http)
    module = chain(admin, reviewer, project)
    pid = project["id"]
    planner = api.with_token(admin.mint_credential("planner", pid, None, "planner-1")["token"])
    worker = api.with_token(planner.assign(module["id"], "worker-1")["worker_token"])
    spike = worker.create_supplementary_task(module["id"], "tech_spike", "Screen size", "Which sizes?")

    def blocked():
        with pytest.raises(Conflict):
            planner.create_node(module["id"], "Other", "build", "Other work.")

    blocked()                                                                   # a draft
    planner.update_node(spike["id"], goal_statement="Screens are at least 320 pixels wide.")
    planner.submit_node(spike["id"])
    blocked()                                                                   # submitted, review pending
    taken = reviewer.take(pid).json()
    reviewer.verdict(taken["review_id"], False, "unsupported")
    blocked()                                                                   # review failed
    planner.update_node(spike["id"], goal_statement="Screen sizes are not settled yet.")
    planner.submit_node(spike["id"])
    pass_all(reviewer, pid)
    assert planner.create_node(module["id"], "Other", "build", "Other work.")["title"] == "Other"


def test_a_failed_review_and_its_reason_stay_in_the_history_after_the_fix(api, http):
    """User 2026-11-30 (build log #138): "Every element carries its full review history (verdict, reason, the
    statement it judged); the node brief and `argument show` present it to the planner/admin."""
    admin, project, reviewer = start(api, http)
    module = chain(admin, reviewer, project)
    pid = project["id"]
    planner = api.with_token(admin.mint_credential("planner", pid, None, "planner-1")["token"])
    item = planner.add_content(module["id"], "Entries live 24 hours", gsn_type="Goal")
    planner.submit_node(module["id"])
    taken = reviewer.take(pid).json()
    reviewer.verdict(taken["review_id"], False, "no quote says 24 hours")
    pass_all(reviewer, pid)
    planner.replace_content(module["id"], item["item"], "Entries live until the user clears them")
    planner.submit_node(module["id"])
    pass_all(reviewer, pid)

    history = {e["id"]: e for e in admin.argument_show(pid)["elements"]}["G1"]["history"]
    assert [(h["verdict"], h["superseded"], h["kind"], h["statement"], h["reason"]) for h in history] == [
        ("failed", True, "element", "Entries live 24 hours", "no quote says 24 hours"),
        ("passed", False, "element", "Entries live until the user clears them", "supported")]

    text = planner.brief(module["id"], "planner")["text"]
    assert '#1 FAILED (superseded) [element] "Entries live 24 hours" no refs: no quote says 24 hours' in text
    assert '#2 passed [element] "Entries live until the user clears them" no refs: supported' in text
    assert "REVIEW HISTORY" not in planner.brief(module["id"], "worker")["text"]


def test_the_admin_overrides_a_failed_review_with_a_note_and_it_stops_blocking(api, http):
    """Roadmap step 4 (build log #142). User: "Always on + admin override"; `planning review override <review> --note
    ...` is for the admin only; the review is marked overridden, the note is kept in its history, it stops blocking."""
    admin, project, reviewer = start(api, http)
    module = chain(admin, reviewer, project)
    pid = project["id"]
    planner = api.with_token(admin.mint_credential("planner", pid, None, "planner-1")["token"])
    planner.add_content(module["id"], "Entries live 24 hours", gsn_type="Goal")
    planner.submit_node(module["id"])
    taken = reviewer.take(pid).json()
    reviewer.verdict(taken["review_id"], False, "no quote says 24 hours")
    pass_all(reviewer, pid)
    with pytest.raises(Conflict):
        planner.create_node(module["id"], "Other", "build", "Other work.")      # the failed review blocks

    with pytest.raises(Forbidden):
        planner.override_review(taken["review_id"], "I say so")                 # admin only
    overridden = admin.override_review(taken["review_id"], "The user confirmed 24 hours on the call.")
    assert (overridden["status"], overridden["verdict"]) == ("overridden", "failed")
    assert planner.create_node(module["id"], "Other", "build", "Other work.")["title"] == "Other"

    element = {e["id"]: e for e in admin.argument_show(pid)["elements"]}["G1"]
    assert element["history"][0]["override_note"] == "The user confirmed 24 hours on the call."
    assert element["history"][0]["reason"] == "no quote says 24 hours"
    text = planner.brief(module["id"], "planner")["text"]
    assert ('#1 FAILED, OVERRIDDEN (The user confirmed 24 hours on the call.) [element] "Entries live 24 hours" '
            'no refs: no quote says 24 hours') in text
