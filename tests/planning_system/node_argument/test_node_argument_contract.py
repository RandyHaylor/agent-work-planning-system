"""node_argument: the node tree as one GSN argument (spec planning/05-spec-gsn-node-tree.md, build log #124). Runs over
the in-process fakes (fake_services)."""
import pytest

from planning_system.contract import Invalid, NotFound
from planning_system.server.domain.case_quotes import case_reference
from planning_system.server.domain.node_argument import node_goal_id
from planning_system.server.domain.project_tree import ElementFields
from planning_system.server.domain.references import parse_citation
from planning_system.server.commands.fakes import fake_services
from assurance_case import reference_to_dict


@pytest.fixture
def world():
    services = fake_services()
    tree = services.tree
    project = tree.create(None, "Cache", "what we're doing", "A cache.", goal_statement="We build a cache.")
    chain = [project]
    for title, level in (("Done", "definition of done"), ("Plan", "high-level plan"), ("Walk", "walkthroughs")):
        chain.append(tree.create(chain[-1].id, title, level, f"{title}."))
    quote = services.references.store_user_exchange("s-1", "Use 72 hours.", "How long?", "2026-11-30T17:00:01+00:00")
    ref = reference_to_dict(case_reference(parse_citation(f"[{quote.id}:2-2]")))
    return services, chain, ref


def add(services, node, element_id, gsn_type, text, refs=(), under=None):
    fields = ElementFields(element_id, gsn_type, tuple(refs), under)
    services.argument.check_element(chain_project(services, node), node.id, fields, text)
    return services.tree.add_content(node.id, text, (), "planner-1", fields)


def chain_project(services, node):
    ancestors = services.tree.ancestors(node.id)
    return ancestors[0].id if ancestors else node.id


def relations(argument, kind):
    return {(r.source, r.target) for r in argument.case.relationships if r.relationship_type.value == kind}


def test_every_node_is_a_goal_and_levels_1_to_4_are_a_support_chain(world):
    services, chain, ref = world
    argument = services.argument.argument(chain[0].id)
    goals = [node_goal_id(n.id) for n in chain]
    assert [e.identifier for e in argument.case.elements] == goals
    assert argument.case.element(goals[0]).statement == "We build a cache."       # the goal statement
    assert argument.case.element(goals[1]).statement == "Done"                    # the title until one is written
    assert relations(argument, "SupportedBy") == set(zip(goals, goals[1:]))
    assert [e.undeveloped for e in argument.case.elements] == [False, False, False, True]   # computed, never stored


def test_content_elements_hang_under_their_node_goal_or_another_element(world):
    services, chain, ref = world
    node = chain[1]
    add(services, node, "G1", "Goal", "Entries live 72 hours")
    add(services, node, "Sn1", "Solution", "The user's answer", [ref], under="G1")
    add(services, node, "C1", "Context", "Phones without network")
    argument = services.argument.argument(chain[0].id)
    goal = node_goal_id(node.id)
    assert {(goal, "G1"), ("G1", "Sn1")} <= relations(argument, "SupportedBy")
    assert relations(argument, "InContextOf") == {(goal, "C1")}
    assert [e.identifier for e in argument.parts(node.id)] == [goal, "G1", "Sn1", "C1"]
    assert argument.case.element("G1").undeveloped is False


def test_the_standing_review_task_is_not_part_of_the_argument(world):
    """Roadmap step 5 (build log #143): "The standing review task is not part of the argument." """
    services, chain, ref = world
    review = services.tree.create(chain[0].id, "citation review", "build", "Review claims.", labels=("review",))
    argument = services.argument.argument(chain[0].id)
    assert node_goal_id(review.id) not in [e.identifier for e in argument.case.elements]
    assert argument.parts(review.id) == ()


def test_only_goals_and_strategies_with_nothing_under_them_are_undeveloped(world):
    """Roadmap step 5: "`undeveloped` is shown only on Goals and Strategies that really are undeveloped." """
    services, chain, ref = world
    node = chain[1]
    add(services, node, "G1", "Goal", "Entries live 72 hours")
    add(services, node, "C1", "Context", "Phones without network")
    add(services, node, "A1", "Assumption", "Phones have storage")
    add(services, node, "Sn1", "Solution", "The user's answer", [ref])
    argument = services.argument.argument(chain[0].id)
    assert {e.identifier for e in argument.case.elements if e.undeveloped} == {"G1", node_goal_id(chain[3].id)}


def test_renaming_an_element_rewrites_its_hand_links(world):
    """Roadmap step 5 (build log #143): a type change issues a new id; the hand links follow it."""
    services, chain, ref = world
    project = chain[0]
    add(services, chain[2], "S1", "Strategy", "Argue over each walkthrough")
    services.argument.link(project.id, "SupportedBy", "S1", node_goal_id(chain[3].id))
    services.argument.rename_element(project.id, "S1", "S2")
    assert [(l.source, l.target) for l in services.argument.links(project.id)] == [("S2", node_goal_id(chain[3].id))]


def test_element_ids_are_gsn_style_and_unique_in_the_project(world):
    services, chain, ref = world
    add(services, chain[1], "G1", "Goal", "a")
    add(services, chain[2], "Sn1", "Solution", "b", [ref])
    assert services.argument.next_element_id(chain[0].id, "Goal") == "G2"
    assert services.argument.next_element_id(chain[0].id, "Solution") == "Sn2"
    assert services.argument.next_element_id(chain[0].id, "Strategy") == "S1"
    with pytest.raises(Invalid):
        services.argument.next_element_id(chain[0].id, "Claim")


def test_gsn_rules_are_checked_before_anything_is_stored(world):
    services, chain, ref = world
    node = chain[1]
    add(services, node, "C1", "Context", "Phones without network")
    with pytest.raises(Invalid):                  # GSN: a Solution needs a reference
        services.argument.check_element(chain[0].id, node.id, ElementFields("Sn1", "Solution", ()), "x")
    with pytest.raises(Invalid):                  # nothing hangs under a Context
        services.argument.check_element(chain[0].id, node.id, ElementFields("G1", "Goal", (), "C1"), "x")
    with pytest.raises(Invalid):                  # `under` must be on the same node
        services.argument.check_element(chain[0].id, chain[2].id, ElementFields("G1", "Goal", (), "C1"), "x")
    assert [e.identifier for e in services.argument.argument(chain[0].id).parts(node.id)][1:] == ["C1"]


def test_under_an_element_of_another_node_names_that_node_and_the_way_to_link_across(world):
    """Roadmap step 10: "The `--under` error is unclear when it points at another node." """
    services, chain, ref = world
    add(services, chain[1], "G1", "Goal", "Entries live 72 hours")
    with pytest.raises(Invalid) as error:
        services.argument.check_element(chain[0].id, chain[2].id, ElementFields("G2", "Goal", (), "G1"), "x")
    message = str(error.value)
    assert f"G1 is in node {chain[1].id}, not node {chain[2].id}" in message
    assert "planning argument link" in message and f"content add {chain[1].id}" in message
    with pytest.raises(Invalid) as error:
        services.argument.check_element(chain[0].id, chain[2].id, ElementFields("G2", "Goal", (), "G9"), "x")
    assert "no open element G9" in str(error.value)


def test_level_5_branching_may_go_through_a_strategy_linked_by_hand(world):
    services, chain, ref = world
    walk = chain[3]
    add(services, walk, "S1", "Strategy", "Argue over each module")
    modules = [services.tree.create(walk.id, f"Module {n}", "module specs", "m") for n in "AB"]
    for module in modules:
        services.argument.link(chain[0].id, "SupportedBy", "S1", node_goal_id(module.id))
    argument = services.argument.argument(chain[0].id)
    supported = relations(argument, "SupportedBy")
    assert (node_goal_id(walk.id), "S1") in supported
    for module in modules:
        assert ("S1", node_goal_id(module.id)) in supported
        assert (node_goal_id(walk.id), node_goal_id(module.id)) not in supported      # through the Strategy only


def test_a_spike_supports_nothing_until_a_planner_links_it(world):
    services, chain, ref = world
    task = services.tree.create(chain[3].id, "Module A", "module specs", "m")
    spike = services.tree.insert_before(task.id, "TTL config", ("tech spike",), "Where is TTL set?")
    add(services, spike, "Sn1", "Solution", "The config file sets it", [ref])
    argument = services.argument.argument(chain[0].id)
    assert not any(node_goal_id(spike.id) == t for _, t in relations(argument, "SupportedBy"))
    services.argument.link(chain[0].id, "SupportedBy", node_goal_id(task.id), "Sn1")
    assert (node_goal_id(task.id), "Sn1") in relations(services.argument.argument(chain[0].id), "SupportedBy")


def test_an_abandoned_node_is_defeated_and_a_challenge_is_a_link(world):
    services, chain, ref = world
    task = services.tree.create(chain[3].id, "Module A", "module specs", "m")
    add(services, task, "G1", "Goal", "Entries live 72 hours")
    escalation = services.tree.insert_before(task.id, "TTL dispute", ("requirement request",), "72h is wrong")
    services.argument.link(chain[0].id, "Challenges", node_goal_id(escalation.id), "G1")
    services.tree.set_state(task.id, "abandoned")
    argument = services.argument.argument(chain[0].id)
    assert argument.case.element(node_goal_id(task.id)).defeated
    assert relations(argument, "Challenges") == {(node_goal_id(escalation.id), "G1")}


def test_hand_links_are_checked_and_can_be_removed(world):
    services, chain, ref = world
    add(services, chain[1], "C1", "Context", "Phones without network")
    with pytest.raises(NotFound):
        services.argument.link(chain[0].id, "SupportedBy", "G9", "C1")
    with pytest.raises(Invalid):                  # GSN: a Context supports nothing
        services.argument.link(chain[0].id, "SupportedBy", "C1", node_goal_id(chain[2].id))
    with pytest.raises(Invalid):                  # SupportedBy cycle
        services.argument.link(chain[0].id, "SupportedBy", node_goal_id(chain[3].id), node_goal_id(chain[1].id))
    assert services.argument.links(chain[0].id) == []
    services.argument.link(chain[0].id, "InContextOf", node_goal_id(chain[2].id), "C1")
    services.argument.unlink(chain[0].id, "InContextOf", node_goal_id(chain[2].id), "C1")
    with pytest.raises(NotFound):
        services.argument.unlink(chain[0].id, "InContextOf", node_goal_id(chain[2].id), "C1")


def test_a_closed_element_leaves_the_argument(world):
    services, chain, ref = world
    item = add(services, chain[1], "G1", "Goal", "Entries live 72 hours")
    note = services.tree.add_content(chain[1].id, "dropped", (), "planner-1")
    services.tree.set_content_status(chain[1].id, item.item, "withdrawn", note.reference_id)
    assert not services.argument.argument(chain[0].id).has("G1")
