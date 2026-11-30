"""case_verification: the wrapper that verifies a node's GSN assurance case through the review ledger (spec
planning/05-spec-assurance-case.md, build log #106). Runs over the in-process fakes (fake_services)."""
import pytest

from assurance_case import ElementType, RelationshipType
from planning_system.server.commands.fakes import fake_services
from planning_system.server.domain.case_quotes import case_reference
from planning_system.server.domain.case_verification import UNREVIEWED, case_subject
from planning_system.server.domain.content_review import Verdict
from planning_system.server.domain.references import parse_citation
from planning_system.server.storage.fakes import in_memory_stores

G, SN, C = ElementType.GOAL, ElementType.SOLUTION, ElementType.CONTEXT
SUPPORTED_BY = RelationshipType.SUPPORTED_BY


@pytest.fixture
def world():
    services = fake_services()
    project = services.tree.create(None, "Cache", "what we're doing", "A cache.")
    node = services.tree.create(project.id, "lifetime", "requirements", "How long entries live.")
    quote = services.references.store_user_exchange("s-1", "Use 72 hours.", "How long?")
    return services, project, node, case_reference(parse_citation(f"[{quote.id}:2-2]"))


def edit(services, project, node, change):
    before = services.cases.for_subject(case_subject(node.id))
    after = services.cases.edit(case_subject(node.id), change)
    opened = services.case_verification.sync(project.id, node.id, before, after)
    return after, opened


def goal_with_solution(citation):
    return lambda e: (e.add_element("G1", G, "Entries live 72 hours").add_element("Sn1", SN, "The user's answer",
                                                                                     references=[citation])
                      .link(SUPPORTED_BY, "G1", "Sn1"))


def test_every_new_element_is_put_up_for_review_and_gates_new_nodes(world):
    services, project, node, citation = world
    case, opened = edit(services, project, node, goal_with_solution(citation))
    assert len(opened) == 2 and {r.target_kind for r in opened} == {"case_element"}
    assert {r.content_reference_id for r in opened} == {f"{case.identifier}#G1", f"{case.identifier}#Sn1"}
    assert {r.id for r in services.reviews.blocking_in_project(project.id)} == {r.id for r in opened}
    assert {s.status for s in services.case_verification.statuses(case).values()} == {"pending"}


def test_an_unchanged_element_is_not_reviewed_again(world):
    services, project, node, citation = world
    edit(services, project, node, goal_with_solution(citation))
    _, opened = edit(services, project, node, lambda e: e.add_element("C1", C, "Phones offline")
                     .link(RelationshipType.IN_CONTEXT_OF, "G1", "C1"))
    assert [r.content_reference_id.split("#")[1] for r in opened] == ["C1"]


def test_a_changed_statement_or_evidence_reopens_the_review(world):
    services, project, node, citation = world
    case, first = edit(services, project, node, lambda e: e.add_element("G1", G, "Entries live 72 hours"))
    _, opened = edit(services, project, node, lambda e: e.add_element("Sn1", SN, "answer", references=[citation])
                     .link(SUPPORTED_BY, "G1", "Sn1"))
    assert sorted(r.content_reference_id.split("#")[1] for r in opened) == ["G1", "Sn1"]   # G1's evidence grew
    assert services.reviews.get(first[0].id).status == "superseded"
    _, opened = edit(services, project, node, lambda e: e.update_element("G1", statement="Entries live 3 days"))
    assert [r.content_reference_id.split("#")[1] for r in opened] == ["G1"]


def test_removing_an_element_supersedes_its_reviews(world):
    services, project, node, citation = world
    case, opened = edit(services, project, node, goal_with_solution(citation))
    edit(services, project, node, lambda e: e.remove_element("Sn1"))
    sn1 = next(r for r in opened if r.content_reference_id.endswith("#Sn1"))
    assert services.reviews.get(sn1.id).status == "superseded"


def test_packet_carries_statement_type_neighbours_and_the_quotes_in_scope(world):
    services, project, node, citation = world
    edit(services, project, node, goal_with_solution(citation))
    packet = services.reviews.take_next(project.id, "reviewer-a")
    assert (packet.kind, packet.element_id, packet.element_type) == ("case_element", "G1", "Goal")
    assert packet.claim_text == "Entries live 72 hours"
    assert "supported by: Sn1 (Solution) The user's answer" in packet.structure
    assert [c.quoted_text for c in packet.citations] == ["Use 72 hours."]       # the Solution under it


def test_a_defeated_solution_supports_nothing(world):
    services, project, node, citation = world
    edit(services, project, node, goal_with_solution(citation))
    edit(services, project, node, lambda e: e.set_defeated("Sn1", True))
    packets = [services.reviews.take_next(project.id, "r") for _ in range(2)]
    goal = next(p for p in packets if p.element_id == "G1")
    assert goal.citations == ()


def test_verdicts_show_in_statuses(world):
    services, project, node, citation = world
    case, _ = edit(services, project, node, goal_with_solution(citation))
    for _ in range(2):
        packet = services.reviews.take_next(project.id, "r")
        services.reviews.submit(packet.review_id, "r", Verdict(packet.element_id == "Sn1", "sentence 1 unsupported"))
    statuses = services.case_verification.statuses(case)
    assert (statuses["G1"].status, statuses["Sn1"].status) == ("failed", "passed")
    assert statuses["G1"].reason == "sentence 1 unsupported"


def test_a_superseded_reference_reopens_every_element_citing_it(world):
    services, project, node, citation = world
    case, _ = edit(services, project, node, goal_with_solution(citation))
    reference_id = citation.source.rsplit(":", 1)[1]
    opened = services.case_verification.reverify_citing(project.id, reference_id)
    assert sorted(r.content_reference_id.split("#")[1] for r in opened) == ["G1", "Sn1"]


def test_supersede_finds_the_citing_cases_through_the_citation_list():
    """Build log #120: "which elements cite X" is read from the list kept beside the cases, not from case JSON."""
    stores = in_memory_stores()
    services = fake_services(stores)
    project = services.tree.create(None, "Cache", "what we're doing", "A cache.")
    node = services.tree.create(project.id, "lifetime", "requirements", "How long entries live.")
    quote = services.references.store_user_exchange("s-1", "Use 72 hours.", "How long?")
    case, _ = edit(services, project, node, goal_with_solution(case_reference(parse_citation(f"[{quote.id}:2-2]"))))
    [row] = stores.case_citations.citing(quote.id)
    assert (row.case_id, row.subject, row.element_id) == (case.identifier, case_subject(node.id), "Sn1")
    saved = stores.case_citations.citing(quote.id)
    stores.case_citations.replace(case.identifier, [])          # the list, not the case, says who cites it
    assert services.case_verification.reverify_citing(project.id, quote.id) == []
    assert services.case_verification.project_citations(project.id) == []
    stores.case_citations.replace(case.identifier, saved)
    opened = services.case_verification.reverify_citing(project.id, quote.id)
    assert sorted(r.content_reference_id.split("#")[1] for r in opened) == ["G1", "Sn1"]


def test_project_citations_list_the_cases_citations(world):
    services, project, node, citation = world
    case, _ = edit(services, project, node, goal_with_solution(citation))
    [cited] = services.case_verification.project_citations(project.id)
    assert (cited.node_id, cited.content_reference_id) == (node.id, f"{case.identifier}#Sn1")


def test_an_element_never_reviewed_is_unreviewed(world):
    services, project, node, citation = world
    case = services.cases.edit(case_subject(node.id), lambda e: e.add_element("G1", G, "x"))
    assert services.case_verification.statuses(case)["G1"].status == UNREVIEWED


def test_a_goal_citing_a_quote_itself_has_it_in_scope(world):
    services, project, node, citation = world
    edit(services, project, node, lambda e: e.add_element("G1", G, "Entries live 72 hours", references=[citation]))
    packet = services.reviews.take_next(project.id, "r")
    assert [c.quoted_text for c in packet.citations] == ["Use 72 hours."]


def test_the_core_reads_the_case_quotes_through_our_provider(world):
    services, project, node, citation = world
    case, _ = edit(services, project, node, goal_with_solution(citation))
    [read] = services.cases.references_of(case.element("Sn1"))
    assert (read.text, read.current, read.label) == ("Use 72 hours.", True, f"[{citation.source.rsplit(':', 1)[1]}:2-2]")
