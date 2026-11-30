"""The node tree IS the GSN argument (planning/GSN-as-node-tree.md, build log #124), through the real api_client and
app (in-memory stores): every node is a Goal and supports its parent; level 5 may branch through a Strategy; a spike's
findings support something only through an explicit link; an escalation that disputes an element is a Challenge; an
abandoned node is Defeated; undeveloped is a state; `argument show` loads every element's quotes."""
import pytest

from planning_system.contract import Conflict, Invalid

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
