"""case_verification: the wrapper that verifies the project's GSN argument (the node tree) through the review ledger:
draft, then submit (spec planning/05-spec-gsn-node-tree.md, build log #124). Runs over the in-process fakes."""
import pytest

from assurance_case import reference_to_dict
from planning_system.server.commands.fakes import fake_services
from planning_system.server.domain.case_quotes import case_reference
from planning_system.server.domain.case_verification import UNREVIEWED, EvidenceCheckSwitches, element_key
from planning_system.server.domain.references import Reference
from planning_system.server.domain.content_review import Verdict
from planning_system.server.domain.node_argument import node_goal_id
from planning_system.server.domain.project_tree import ElementFields
from planning_system.server.domain.references import parse_citation
from planning_system.server.storage.fakes import in_memory_stores


@pytest.fixture
def world():
    stores = in_memory_stores()
    services = fake_services(stores)
    project = services.tree.create(None, "Cache", "what we're doing", "A cache.", goal_statement="We build a cache.")
    node = services.tree.create(project.id, "lifetime", "definition of done", "How long entries live.",
                                goal_statement="Entries expire on time.")
    quote = services.references.store_user_exchange("s-1", "Use 72 hours.", "How long?", "2026-11-30T17:00:01+00:00")
    ref = reference_to_dict(case_reference(parse_citation(f"[{quote.id}:2-2]")))
    return services, stores, project, node, ref, quote.id


def write(services, project, node, element_id, gsn_type, text, refs=(), under=None, replaces=None):
    fields = ElementFields(element_id, gsn_type, tuple(refs), under)
    services.argument.check_element(project.id, node.id, fields, text)
    if replaces is None:
        item = services.tree.add_content(node.id, text, (), "planner-1", fields)
    else:
        item = services.tree.replace_content(node.id, replaces, text, None, fields)
    services.case_verification.record_citations(project.id, node.id, fields)
    return item


def goal_with_solution(services, project, node, ref):
    write(services, project, node, "G1", "Goal", "Entries live 72 hours")
    return write(services, project, node, "Sn1", "Solution", "The user's answer", [ref], under="G1")


def ids(records):
    return sorted(r.content_reference_id.split("#")[1] for r in records)


def test_parts_are_drafts_until_submitted_then_each_is_reviewed_once(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    assert services.reviews.blocking_in_project(project.id) == []              # nothing reviewed while drafting
    assert services.case_verification.draft_nodes(project.id) == [project.id, node.id]
    opened = services.case_verification.submit(project.id, node.id)
    assert ids(opened) == sorted([node_goal_id(node.id), "G1", "Sn1"])
    assert {r.target_kind for r in opened} == {"element"}
    assert services.case_verification.draft_nodes(project.id) == [project.id]
    assert services.case_verification.submit(project.id, node.id) == []        # nothing changed: nothing reopened


def test_a_changed_part_is_a_draft_again_and_only_it_and_what_relies_on_it_are_reviewed_again(world):
    services, stores, project, node, ref, _ = world
    item = goal_with_solution(services, project, node, ref)
    first = services.case_verification.submit(project.id, node.id)
    write(services, project, node, "Sn1", "Solution", "The user said 72 hours", [ref], "G1", item.item)
    assert services.case_verification.draft_nodes(project.id) == [project.id, node.id]
    opened = services.case_verification.submit(project.id, node.id)
    assert ids(opened) == ["G1", "Sn1"]                  # G1 relies on Sn1 directly (build log #136)
    old_sn1 = next(r for r in first if r.content_reference_id.endswith("#Sn1"))
    assert services.reviews.get(old_sn1.id).status == "superseded"


def test_the_goal_statement_is_a_part(world):
    services, stores, project, node, ref, _ = world
    services.case_verification.submit(project.id, node.id)
    services.tree.update(node.id, goal_statement="Entries expire after 72 hours.")
    assert ids(services.case_verification.submit(project.id, node.id)) == [node_goal_id(node.id)]


def test_packet_carries_statement_type_neighbours_and_the_quotes_in_scope(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    services.case_verification.submit(project.id, node.id)
    packets = {p.element_id: p for p in (services.reviews.take_next(project.id, "r") for _ in range(3))}
    goal = packets["G1"]
    assert (goal.kind, goal.element_type, goal.claim_text, goal.judge_type) == ("element", "Goal",
                                                                                "Entries live 72 hours", True)
    assert "supported by: Sn1 (Solution) The user's answer" in goal.structure
    assert [c.quoted_text for c in goal.citations] == ["Use 72 hours."]          # the Solution directly under it
    assert goal.relies_on == ()
    node_goal = packets[node_goal_id(node.id)]
    assert node_goal.judge_type is False and node_goal.claim_text == "Entries expire on time."
    assert node_goal.citations == ()                                             # G1's Solution is not its own
    assert node_goal.relies_on == ("G1 (Goal) Entries live 72 hours",)


# Direct scope (build log #134). User 2026-11-30: "a Goal is judged on what's directly under it (child Goals + its
# Solutions), not all evidence below."

def test_a_goal_relies_on_its_child_goals_statement_not_on_their_evidence(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    services.case_verification.submit(project.id, project.id)
    packet = services.reviews.take_next(project.id, "r")
    assert packet.element_id == node_goal_id(project.id)
    assert packet.citations == ()
    assert packet.relies_on == (f"{node_goal_id(node.id)} (Goal) Entries expire on time.",)


def test_a_solution_directly_under_a_node_goal_is_its_evidence(world):
    services, stores, project, node, ref, _ = world
    write(services, project, node, "Sn1", "Solution", "The user's answer", [ref])
    services.case_verification.submit(project.id, node.id)
    packet = next(p for p in (services.reviews.take_next(project.id, "r") for _ in range(2))
                  if p.element_id == node_goal_id(node.id))
    assert [c.quoted_text for c in packet.citations] == ["Use 72 hours."] and packet.relies_on == ()


def test_a_strategy_relies_on_the_goals_under_it_and_its_goal_reaches_through_the_strategy(world):
    """Build log #141 (agent interpretation): a Strategy is a step of the argument, so the Goal over it is judged on
    the Strategy and on what is under it. User 2026-12-01: "a high-level Goal is backed by the Goals/Strategy under
    it"."""
    services, stores, project, node, ref, _ = world
    child = services.tree.create(node.id, "store", "build", "Store entries.", goal_statement="Entries are stored.")
    write(services, project, child, "Sn1", "Solution", "The user's answer", [ref])
    write(services, project, node, "S1", "Strategy", "Argue over each storage step")
    services.argument.link(project.id, "SupportedBy", "S1", node_goal_id(child.id))
    services.case_verification.submit(project.id, node.id)
    packets = {p.element_id: p for p in (services.reviews.take_next(project.id, "r") for _ in range(2))}
    assert packets["S1"].relies_on == (f"{node_goal_id(child.id)} (Goal) Entries are stored.",)
    assert packets["S1"].citations == ()
    assert packets[node_goal_id(node.id)].relies_on == (
        "S1 (Strategy) Argue over each storage step",
        f"{node_goal_id(child.id)} (Goal, under S1) Entries are stored.")


# Two checks (build log #141). User 2026-12-01: "Yes, two checks" ("Evidence check (Solutions, quote-backed Goals):
# 'does the quote say this?' ... Argument check (Goals/Strategies with support below): 'do the elements under it
# together support this claim?'"). Which check is read from the structure, never from a label.

def packets_of(services, project, count):
    return {p.element_id: p for p in (services.reviews.take_next(project.id, "r") for _ in range(count))}


def test_an_element_with_support_under_it_gets_the_argument_check_and_the_rest_the_evidence_check(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    write(services, project, node, "G2", "Goal", "Entries are small", [ref])            # own references only
    write(services, project, node, "G3", "Goal", "Entries are compressed")              # undeveloped
    write(services, project, node, "C1", "Context", "The cache runs on one host", [ref], under="G1")
    services.case_verification.submit(project.id, node.id)
    packets = packets_of(services, project, 6)
    assert {k: p.check for k, p in packets.items()} == {
        node_goal_id(node.id): "argument", "G1": "argument", "Sn1": "evidence", "G2": "evidence",
        "G3": "evidence", "C1": "evidence"}
    assert packets["G1"].context == ("C1 (Context) The cache runs on one host",)
    assert packets["Sn1"].context == ()


def test_a_goal_with_its_own_references_and_support_under_it_gets_the_argument_check_with_both(world):
    services, stores, project, node, ref, _ = world
    other = services.references.store_user_exchange("s-1", "Keep entries small.", "Size?", "2026-11-30T17:00:02+00:00")
    own = reference_to_dict(case_reference(parse_citation(f"[{other.id}:2-2]")))
    write(services, project, node, "G1", "Goal", "Entries live 72 hours and stay small", [own])
    write(services, project, node, "Sn1", "Solution", "The user's answer", [ref], under="G1")
    services.case_verification.submit(project.id, node.id)
    goal = packets_of(services, project, 3)["G1"]
    assert goal.check == "argument"
    assert sorted(c.quoted_text for c in goal.citations) == ["Keep entries small.", "Use 72 hours."]


def test_a_defeated_child_leaves_its_parent_on_the_evidence_check(world):
    services, stores, project, node, ref, _ = world
    services.tree.set_state(node.id, "abandoned")
    services.case_verification.submit(project.id, project.id)
    assert services.reviews.take_next(project.id, "r").check == "evidence"


def test_a_defeated_node_supports_nothing(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    services.tree.set_state(node.id, "abandoned")
    services.case_verification.submit(project.id, project.id)
    packet = services.reviews.take_next(project.id, "r")
    assert (packet.citations, packet.relies_on) == ((), ())
    assert services.case_verification.draft_nodes(project.id) == []             # abandoned nodes are not drafts


def test_verdicts_show_in_statuses(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    services.case_verification.submit(project.id, node.id)
    for _ in range(3):
        packet = services.reviews.take_next(project.id, "r")
        services.reviews.submit(packet.review_id, "r", Verdict(packet.element_id != "G1", "sentence 1 unsupported"))
    statuses = services.case_verification.statuses(services.argument.argument(project.id))
    assert (statuses["G1"].status, statuses["Sn1"].status) == ("failed", "passed")
    assert statuses["G1"].reason == "sentence 1 unsupported" and not statuses["G1"].draft
    assert statuses[node_goal_id(project.id)].status == UNREVIEWED and statuses[node_goal_id(project.id)].draft


def test_a_superseded_reference_gets_a_supersede_review_of_every_submitted_element_with_it_in_scope(world):
    services, stores, project, node, ref, quote_id = world
    goal_with_solution(services, project, node, ref)
    newer = services.references.store_user_exchange("s-1", "Use 24 hours.", "Sure?", "2026-11-30T17:00:03+00:00")
    assert services.case_verification.reverify_citing(project.id, quote_id, newer.id) == []   # nothing submitted
    services.case_verification.submit(project.id, node.id)
    opened = services.case_verification.reverify_citing(project.id, quote_id, newer.id)
    assert ids(opened) == ["G1", "Sn1"]                    # the node Goal only relies on G1: not in its scope
    assert {(r.target_kind, r.replaces_reference_id, r.against_reference_id) for r in opened} == {
        ("supersede", quote_id, newer.id)}


def test_after_a_supersede_a_fixed_child_goal_re_reviews_the_parent_through_the_chain(world):
    """Build log #134 (agent interpretation): the parent Goal gets no supersede review; the child Goal does and
    gates; when the fix changes the child Goal's statement, the child's submit re-reviews the parent."""
    services, stores, project, node, ref, quote_id = world
    write(services, project, node, "Sn1", "Solution", "The user's answer", [ref])
    services.case_verification.submit(project.id, project.id)
    services.case_verification.submit(project.id, node.id)
    newer = services.references.store_user_exchange("s-1", "Use 24 hours.", "Sure?", "2026-11-30T17:00:04+00:00")
    opened = services.case_verification.reverify_citing(project.id, quote_id, newer.id)
    assert ids(opened) == sorted([node_goal_id(node.id), "Sn1"])
    services.tree.update(node.id, goal_statement="Entries expire after 24 hours.")
    assert ids(services.case_verification.submit(project.id, node.id)) == sorted([node_goal_id(project.id),
                                                                                  node_goal_id(node.id)])


def test_supersede_finds_the_citing_elements_through_the_citation_list(world):
    """Build log #120: "which elements cite X" is read from the list kept beside the elements."""
    services, stores, project, node, ref, quote_id = world
    goal_with_solution(services, project, node, ref)
    services.case_verification.submit(project.id, node.id)
    [row] = stores.element_citations.citing(quote_id)
    assert (row.project_id, row.node_id, row.element_id) == (project.id, node.id, "Sn1")
    stores.element_citations.replace(project.id, "Sn1", [])
    assert services.case_verification.reverify_citing(project.id, quote_id, "ref-newer") == []
    assert services.case_verification.project_citations(project.id) == []


def test_project_citations_list_the_elements_citations(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    [cited] = services.case_verification.project_citations(project.id)
    assert (cited.node_id, cited.content_reference_id) == (node.id, element_key(project.id, "Sn1"))


def test_forgetting_a_closed_element_supersedes_its_reviews_and_citations(world):
    services, stores, project, node, ref, quote_id = world
    goal_with_solution(services, project, node, ref)
    opened = services.case_verification.submit(project.id, node.id)
    services.case_verification.forget(project.id, "Sn1")
    sn1 = next(r for r in opened if r.content_reference_id.endswith("#Sn1"))
    assert services.reviews.get(sn1.id).status == "superseded"
    assert stores.element_citations.citing(quote_id) == []


def test_review_tasks_are_never_drafts(world):
    services, stores, project, node, ref, _ = world
    review = services.tree.create(node.id, "review", "build", "Review claims.", labels=("review",))
    assert review.id not in services.case_verification.draft_nodes(project.id)


# Re-review on child submit (build log #131, #134). User 2026-11-29: "Re-review on child submit"; 2026-11-30:
# "Match GSN: re-review direct parent only".

def test_a_child_submit_re_reviews_the_parent_goal_that_relies_on_it(world):
    services, stores, project, node, ref, _ = world
    [first] = services.case_verification.submit(project.id, project.id)
    goal_with_solution(services, project, node, ref)
    opened = services.case_verification.submit(project.id, node.id)
    assert ids(opened) == sorted([node_goal_id(project.id), node_goal_id(node.id), "G1", "Sn1"])
    assert services.reviews.get(first.id).status == "superseded"
    parent = next(r for r in opened if r.content_reference_id.endswith(f"#{node_goal_id(project.id)}"))
    packet = next(p for p in (services.reviews.take_next(project.id, "r") for _ in range(4))
                  if p.element_id == node_goal_id(project.id))
    assert packet.review_id == parent.id and packet.citations == ()
    assert packet.relies_on == (f"{node_goal_id(node.id)} (Goal) Entries expire on time.",)
    assert services.case_verification.draft_nodes(project.id) == []            # a re-review leaves no draft


def test_a_changed_child_goal_statement_re_reviews_the_parent(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    services.case_verification.submit(project.id, project.id)
    services.case_verification.submit(project.id, node.id)
    services.tree.update(node.id, goal_statement="Entries expire after 72 hours.")
    assert ids(services.case_verification.submit(project.id, node.id)) == sorted([node_goal_id(project.id),
                                                                                  node_goal_id(node.id)])


def test_a_change_deeper_in_the_child_does_not_re_review_the_parent(world):
    """Sn1 is directly under G1 (same node, re-reviewed, build log #136), not under the parent node's Goal."""
    services, stores, project, node, ref, _ = world
    item = goal_with_solution(services, project, node, ref)
    services.case_verification.submit(project.id, project.id)
    services.case_verification.submit(project.id, node.id)
    write(services, project, node, "Sn1", "Solution", "The user said 72 hours", [ref], "G1", item.item)
    assert ids(services.case_verification.submit(project.id, node.id)) == ["G1", "Sn1"]


# Same-node re-review (build log #136). User 2026-11-30: "Yes, same rule" ("Any element whose direct support changed
# on submit is re-reviewed, same node or parent node.").

def test_a_changed_part_re_reviews_the_same_node_goal_that_relies_on_it(world):
    services, stores, project, node, ref, _ = world
    item = write(services, project, node, "G1", "Goal", "Entries live 72 hours")
    write(services, project, node, "Sn1", "Solution", "The user's answer", [ref], under="G1")
    services.case_verification.submit(project.id, node.id)
    write(services, project, node, "G1", "Goal", "Entries expire after 24 hours", replaces=item.item)
    opened = services.case_verification.submit(project.id, node.id)
    assert ids(opened) == sorted([node_goal_id(node.id), "G1"])
    assert len(opened) == len({r.content_reference_id for r in opened})       # each opened once


def test_an_element_changed_in_the_same_submit_is_opened_once(world):
    services, stores, project, node, ref, _ = world
    item = goal_with_solution(services, project, node, ref)
    services.case_verification.submit(project.id, node.id)
    services.tree.update(node.id, goal_statement="Entries expire after 72 hours.")
    write(services, project, node, "Sn1", "Solution", "The user said 72 hours", [ref], "G1", item.item)
    opened = services.case_verification.submit(project.id, node.id)
    assert ids(opened) == sorted([node_goal_id(node.id), "G1", "Sn1"])


def test_a_strategy_of_the_parent_node_over_the_child_and_the_goal_over_the_strategy_are_re_reviewed(world):
    """Build log #141: the parent's Goal reaches through S1 to the child's Goal, so both are re-reviewed."""
    services, stores, project, node, ref, _ = world
    child = services.tree.create(node.id, "store", "build", "Store entries.", goal_statement="Entries are stored.")
    write(services, project, node, "S1", "Strategy", "Argue over each storage step")
    services.argument.link(project.id, "SupportedBy", "S1", node_goal_id(child.id))
    services.case_verification.submit(project.id, node.id)
    opened = services.case_verification.submit(project.id, child.id)
    assert ids(opened) == sorted([node_goal_id(child.id), node_goal_id(node.id), "S1"])


def test_a_draft_parent_is_left_to_its_own_submit(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    assert ids(services.case_verification.submit(project.id, node.id)) == sorted([node_goal_id(node.id), "G1", "Sn1"])


def test_an_unlinked_spike_does_not_re_review_the_parent(world):
    services, stores, project, node, ref, _ = world
    services.case_verification.submit(project.id, node.id)
    spike = services.tree.create(node.id, "spike", "build", "Try it.", labels=("tech spike",),
                                 goal_statement="Redis fits.")
    write(services, project, spike, "Sn1", "Solution", "The user's answer", [ref])
    assert ids(services.case_verification.submit(project.id, spike.id)) == sorted([node_goal_id(spike.id), "Sn1"])


def test_only_the_direct_parent_is_re_reviewed(world):
    services, stores, project, node, ref, _ = world
    child = services.tree.create(node.id, "store", "build", "Store entries.", goal_statement="Entries are stored.")
    services.case_verification.submit(project.id, project.id)
    services.case_verification.submit(project.id, node.id)
    write(services, project, child, "Sn1", "Solution", "The user's answer", [ref])
    opened = services.case_verification.submit(project.id, child.id)
    assert ids(opened) == sorted([node_goal_id(node.id), node_goal_id(child.id), "Sn1"])


def test_a_changed_context_re_reviews_the_element_it_is_in_context_of(world):
    """Build log #143 (lead's brief, same rule as "Yes, same rule"): changing a Context / Assumption / Justification
    re-reviews the element it is InContextOf."""
    services, stores, project, node, ref, _ = world
    write(services, project, node, "G1", "Goal", "Entries live 72 hours")
    write(services, project, node, "Sn1", "Solution", "The user's answer", [ref], under="G1")
    context = write(services, project, node, "C1", "Context", "Phones without network", under="G1")
    assumption = write(services, project, node, "A1", "Assumption", "Phones have storage")
    services.case_verification.submit(project.id, node.id)
    write(services, project, node, "C1", "Context", "Phones offline for days", under="G1", replaces=context.item)
    assert ids(services.case_verification.submit(project.id, node.id)) == ["C1", "G1"]
    write(services, project, node, "A1", "Assumption", "Phones have 1 GB free", replaces=assumption.item)
    assert ids(services.case_verification.submit(project.id, node.id)) == sorted(["A1", node_goal_id(node.id)])


def test_history_says_why_each_review_was_opened(world):
    """Roadmap step 5: "The review history says why a re-review happened (a child changed, or a supersede)." """
    services, stores, project, node, ref, quote_id = world
    item = write(services, project, node, "G1", "Goal", "Entries live 72 hours")
    sn1 = write(services, project, node, "Sn1", "Solution", "The user's answer", [ref], under="G1")
    context = write(services, project, node, "C1", "Context", "Phones without network", under="G1")
    services.case_verification.submit(project.id, node.id)
    write(services, project, node, "Sn1", "Solution", "The user said 72 hours", [ref], "G1", sn1.item)
    write(services, project, node, "C1", "Context", "Phones offline for days", under="G1", replaces=context.item)
    services.case_verification.submit(project.id, node.id)
    write(services, project, node, "G1", "Goal", "Entries live three days", replaces=item.item)
    services.case_verification.submit(project.id, node.id)
    newer = services.references.store_user_exchange("s-1", "Use 24 hours.", "Sure?", "2026-11-30T17:00:05+00:00")
    services.case_verification.reverify_citing(project.id, quote_id, newer.id)
    assert [h.because for h in services.case_verification.history(project.id, "G1")] == [
        "submitted", "re-review: Sn1 (under it) and C1 (its context) changed", "changed since its last review",
        f"{quote_id} was superseded by {newer.id}"]
    sn1_history = services.case_verification.history(project.id, "Sn1")
    assert [(h.kind, h.because) for h in sn1_history] == [
        ("element", "submitted"), ("element", "changed since its last review"),
        ("supersede", f"{quote_id} was superseded by {newer.id}")]


def test_a_renamed_element_keeps_its_review_history(world):
    """Build log #143: a type change issues a new id; the element's reviews and citations follow it."""
    services, stores, project, node, ref, quote_id = world
    write(services, project, node, "C1", "Context", "Entries live 72 hours", [ref])
    services.case_verification.submit(project.id, node.id)
    decide(services, project, "C1", False, "wrong type: a decision")
    services.case_verification.rename(project.id, "C1", "G1")
    assert [(h.verdict, h.reason) for h in services.case_verification.history(project.id, "G1")] == [
        ("failed", "wrong type: a decision")]
    assert services.case_verification.history(project.id, "C1") == ()
    assert stores.element_citations.citing(quote_id) == []          # rewritten when the renamed element is stored


# Config switches (roadmap step 6, build log #144). User 2026-12-01: "Keep both switches"; 2026-11-28: "The citation
# reviews for web or user - either can be disabled in config too but default is both enabled."

def switched_world(world, **switches):
    """The world's services rebuilt with the switches, plus a stored document and a reference to its line 2."""
    _, stores, project, node, ref, _ = world
    stores.references.save(Reference("ref-doc", "document", "Cache guide\nEntries expire after 72 hours.", "sha-d"))
    document = reference_to_dict(case_reference(parse_citation("[ref-doc:2-2]")))
    return fake_services(stores, EvidenceCheckSwitches(**switches)), stores, project, node, ref, document


def opened_by_id(records):
    return {r.content_reference_id.split("#")[1]: r for r in records}


def test_both_evidence_checks_are_on_by_default():
    assert EvidenceCheckSwitches() == EvidenceCheckSwitches(user_quotes=True, documents=True)


def test_with_user_quote_checks_off_a_solution_citing_only_user_quotes_is_not_checked(world):
    services, stores, project, node, ref, document = switched_world(world, user_quotes=False)
    write(services, project, node, "G1", "Goal", "Entries live 72 hours")
    write(services, project, node, "Sn1", "Solution", "The user's answer", [ref], under="G1")
    write(services, project, node, "Sn2", "Solution", "The cache guide", [document], under="G1")
    write(services, project, node, "Sn3", "Solution", "Both", [ref, document], under="G1")
    opened = opened_by_id(services.case_verification.submit(project.id, node.id))
    sn1 = services.reviews.get(opened["Sn1"].id)
    assert (sn1.status, sn1.reason) == ("skipped", "evidence check of Solutions citing user quotes is off in config")
    assert {i: services.reviews.get(opened[i].id).status for i in ("G1", "Sn2", "Sn3")} == {
        "G1": "pending", "Sn2": "pending", "Sn3": "pending"}            # the argument check always runs
    assert sn1.id not in {r.id for r in services.reviews.blocking_in_project(project.id)}
    assert [h.verdict for h in services.case_verification.history(project.id, "Sn1")] == ["skipped"]
    assert services.case_verification.statuses(services.argument.argument(project.id))["Sn1"].draft is False


def test_with_document_checks_off_only_document_solutions_are_not_checked(world):
    services, stores, project, node, ref, document = switched_world(world, documents=False)
    write(services, project, node, "Sn1", "Solution", "The user's answer", [ref])
    write(services, project, node, "Sn2", "Solution", "The cache guide", [document])
    opened = opened_by_id(services.case_verification.submit(project.id, node.id))
    assert services.reviews.get(opened["Sn1"].id).status == "pending"
    assert services.reviews.get(opened["Sn2"].id).reason == "evidence check of Solutions citing documents is off in " \
                                                            "config"


# Review history (build log #138). User 2026-11-30: "So when a review fails, the REASON it fails must be added somehow
# ... in a review history that is visible and presented to the planner/admin agent who's iterating on it."

def decide(services, project, element_id, passed, reason):
    """Takes pending reviews until the element's comes up, decides it, puts the others back."""
    held = []
    while True:
        packet = services.reviews.take_next(project.id, "r")
        assert packet is not None, f"no pending review for {element_id}"
        if packet.element_id == element_id:
            services.reviews.submit(packet.review_id, "r", Verdict(passed, reason))
            break
        held.append(packet.review_id)
    for review_id in held:
        services.reviews.release(review_id, "r")


def test_history_keeps_each_review_with_the_statement_it_judged_and_its_reason(world):
    services, stores, project, node, ref, _ = world
    item = write(services, project, node, "G1", "Goal", "Entries live 24 hours", [ref])
    services.case_verification.submit(project.id, node.id)
    decide(services, project, "G1", False, "quote says 72 hours, not 24")
    write(services, project, node, "G1", "Goal", "Entries live 72 hours", [ref], replaces=item.item)
    services.case_verification.submit(project.id, node.id)
    decide(services, project, "G1", True, "matches the quote")
    history = services.case_verification.history(project.id, "G1")
    assert [(h.verdict, h.superseded, h.kind, h.statement, h.reason) for h in history] == [
        ("failed", True, "element", "Entries live 24 hours", "quote says 72 hours, not 24"),
        ("passed", False, "element", "Entries live 72 hours", "matches the quote")]
    assert all(len(h.references) == 1 and h.references[0] for h in history)
    assert history[0].decided_at is not None and history[0].created_at < history[1].created_at


def test_history_shows_pending_and_undecided_superseded_reviews_and_no_quote_checks(world):
    services, stores, project, node, ref, _ = world
    item = write(services, project, node, "G1", "Goal", "Entries live 24 hours")
    services.case_verification.submit(project.id, node.id)
    write(services, project, node, "G1", "Goal", "Entries live 72 hours", replaces=item.item)
    services.case_verification.submit(project.id, node.id)
    services.reviews.open_quote_check(project.id, node.id, element_key(project.id, "G1"), "ref-x")
    history = services.case_verification.history(project.id, "G1")
    assert [(h.verdict, h.superseded, h.statement) for h in history] == [
        ("superseded", True, "Entries live 24 hours"), ("pending", False, "Entries live 72 hours")]
    assert services.case_verification.history(project.id, "G9") == ()


def test_node_histories_lists_each_part_of_the_node_in_order(world):
    services, stores, project, node, ref, _ = world
    goal_with_solution(services, project, node, ref)
    services.case_verification.submit(project.id, node.id)
    decide(services, project, "G1", False, "no quote says that")
    parts = services.case_verification.node_histories(node.id)
    assert [p.element for p in parts] == [f"{node_goal_id(node.id)} Goal", "G1 Goal", "Sn1 Solution"]
    assert [(h.verdict, h.reason) for h in parts[1].reviews] == [("failed", "no quote says that")]
