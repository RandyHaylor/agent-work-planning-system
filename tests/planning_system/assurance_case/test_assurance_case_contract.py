"""Contract tests of the standalone assurance_case core (GSN, spec planning/05-spec-assurance-case.md).
The core knows nothing of planning, AI, quotes or reviews: only GSN structure."""
import pytest

from assurance_case import (AssuranceCases, CaseNotFound, ElementType, IllFormedCase, InMemoryCaseStore, Reference,
                            ReferenceProvider, RelationshipType, Selector, UnknownElement, case_from_document,
                            case_to_document, reference_from_dict, reference_to_dict)

G, S, SN, C, A, J = (ElementType.GOAL, ElementType.STRATEGY, ElementType.SOLUTION, ElementType.CONTEXT,
                     ElementType.ASSUMPTION, ElementType.JUSTIFICATION)
SUPPORTED_BY, IN_CONTEXT_OF, CHALLENGES = (RelationshipType.SUPPORTED_BY, RelationshipType.IN_CONTEXT_OF,
                                           RelationshipType.CHALLENGES)
LINES = "http://tools.ietf.org/rfc/rfc5147"
EVIDENCE = Reference("https://example.org/logs/save.txt", Selector("FragmentSelector", "line=0,3", LINES))
R = Reference("https://example.org/r")


@pytest.fixture
def cases():
    return AssuranceCases(InMemoryCaseStore())


def small_case(cases):
    return cases.edit("subject-1", lambda e: (
        e.add_element("G1", G, "The app works offline")
         .add_element("S1", S, "Argument over each feature")
         .add_element("G2", G, "Saving works offline")
         .add_element("Sn1", SN, "Test log of offline save", references=[EVIDENCE])
         .add_element("C1", C, "Phones without network")
         .link(SUPPORTED_BY, "G1", "S1").link(SUPPORTED_BY, "S1", "G2").link(SUPPORTED_BY, "G2", "Sn1")
         .link(IN_CONTEXT_OF, "G1", "C1")))


def test_build_and_query_a_case(cases):
    case = small_case(cases)
    assert case.subject == "subject-1"
    assert [e.identifier for e in case.supported_by("G1")] == ["S1"]
    assert [e.identifier for e in case.in_context_of("G1")] == ["C1"]
    assert {e.identifier for e in case.support_subtree("G1")} == {"S1", "G2", "Sn1"}
    assert case.element("Sn1").references == (EVIDENCE,)
    assert cases.for_subject("subject-1") == case
    assert cases.for_subject("other") is None


def test_open_returns_an_empty_case_once(cases):
    first = cases.open("s")
    assert first.elements == () and cases.open("s").identifier == first.identifier


@pytest.mark.parametrize("source_type,target_type,kind", [
    (SN, G, SUPPORTED_BY), (C, G, SUPPORTED_BY), (S, S, SUPPORTED_BY), (S, SN, SUPPORTED_BY),
    (G, G, IN_CONTEXT_OF), (G, SN, IN_CONTEXT_OF), (C, A, IN_CONTEXT_OF), (S, G, CHALLENGES), (C, G, CHALLENGES)])
def test_connections_gsn_does_not_permit_are_refused(cases, source_type, target_type, kind):
    with pytest.raises(IllFormedCase):
        cases.edit("s", lambda e: e.add_element("X1", source_type, "x", references=[R] if source_type == SN else ())
                   .add_element("X2", target_type, "y", references=[R] if target_type == SN else ())
                   .link(kind, "X1", "X2"))


@pytest.mark.parametrize("target_type", [G, S, SN, C, A, J])
def test_challenges_come_from_goals_and_solutions_to_any_element(cases, target_type):
    case = cases.edit("s", lambda e: e.add_element("CG1", G, "counter")
                      .add_element("X", target_type, "x", references=[R] if target_type == SN else ())
                      .link(CHALLENGES, "CG1", "X"))
    assert [e.identifier for e in case.challenges_to("X")] == ["CG1"]


def test_supported_by_cycles_are_refused(cases):
    with pytest.raises(IllFormedCase, match="cycle"):
        cases.edit("s", lambda e: e.add_element("G1", G, "a").add_element("G2", G, "b")
                   .link(SUPPORTED_BY, "G1", "G2").link(SUPPORTED_BY, "G2", "G1"))


def test_identifiers_are_mandatory_and_unique(cases):
    with pytest.raises(IllFormedCase):
        cases.edit("s", lambda e: e.add_element("", G, "a"))
    with pytest.raises(IllFormedCase):
        cases.edit("s", lambda e: e.add_element("G1", G, "a").add_element("G1", G, "b"))


def test_statement_is_required(cases):
    with pytest.raises(IllFormedCase):
        cases.edit("s", lambda e: e.add_element("G1", G, "  "))


def test_a_solution_needs_a_reference_and_every_element_may_carry_them(cases):
    with pytest.raises(IllFormedCase):
        cases.edit("s", lambda e: e.add_element("Sn1", SN, "a"))
    case = cases.edit("s", lambda e: e.add_element("G1", G, "a", references=[R]).add_element("C1", C, "c",
                                                                                              references=[EVIDENCE]))
    assert case.element("G1").references == (R,) and case.element("C1").references == (EVIDENCE,)
    case = cases.edit("s", lambda e: e.update_element("G1", references=[R, EVIDENCE]))
    assert case.element("G1").references == (R, EVIDENCE)
    with pytest.raises(IllFormedCase):
        cases.edit("s", lambda e: e.update_element("G1", references=[R, R]))
    with pytest.raises(IllFormedCase):
        cases.edit("s", lambda e: e.update_element("G1", references=[Reference(" ")]))


def test_undeveloped_only_on_goals_and_strategies_and_defeated_on_any(cases):
    case = cases.edit("s", lambda e: e.add_element("G1", G, "a").set_undeveloped("G1", True)
                      .add_element("C1", C, "c").set_defeated("C1", True))
    assert case.element("G1").undeveloped and case.element("C1").defeated
    with pytest.raises(IllFormedCase):
        cases.edit("s", lambda e: e.set_undeveloped("C1", True))


def test_unknown_elements_are_named(cases):
    small_case(cases)
    with pytest.raises(UnknownElement, match="G9"):
        cases.edit("subject-1", lambda e: e.link(SUPPORTED_BY, "G1", "G9"))
    with pytest.raises(UnknownElement):
        cases.edit("subject-1", lambda e: e.update_element("G9", statement="x"))


def test_update_unlink_and_remove(cases):
    small_case(cases)
    case = cases.edit("subject-1", lambda e: e.update_element("G2", statement="Saving and loading work offline")
                      .unlink(IN_CONTEXT_OF, "G1", "C1").remove_element("Sn1"))
    assert case.element("G2").statement == "Saving and loading work offline"
    assert case.in_context_of("G1") == () and case.supported_by("G2") == ()
    assert "Sn1" not in {e.identifier for e in case.elements}


def test_a_failed_edit_stores_nothing(cases):
    before = small_case(cases)
    with pytest.raises(IllFormedCase):
        cases.edit("subject-1", lambda e: e.add_element("G3", G, "x").link(SUPPORTED_BY, "Sn1", "G3"))
    assert cases.for_subject("subject-1") == before


def test_get_unknown_case(cases):
    with pytest.raises(CaseNotFound):
        cases.get("case-missing")


def test_document_round_trip_and_schema(cases):
    case = small_case(cases)
    document = case_to_document(case)
    assert document["elements"]["G1"] == {"type": "Goal", "statement": "The app works offline",
                                          "supportedBy": ["S1"], "inContextOf": ["C1"]}
    assert document["elements"]["Sn1"]["references"] == [
        {"source": "https://example.org/logs/save.txt",
         "selector": {"type": "FragmentSelector", "value": "line=0,3", "conformsTo": LINES}}]
    assert case_from_document(document) == case


def test_a_document_breaking_the_schema_is_refused(cases):
    document = case_to_document(small_case(cases))
    document["elements"]["G1"]["type"] = "Claim"
    with pytest.raises(IllFormedCase):
        case_from_document(document)


def test_a_reference_round_trips_and_a_malformed_one_is_refused():
    assert reference_from_dict(reference_to_dict(EVIDENCE)) == EVIDENCE
    assert reference_to_dict(R) == {"source": "https://example.org/r"}
    for bad in ({}, {"source": ""}, {"source": "x", "quote": "copied text"}, {"source": "x", "selector": {"type": "T"}}):
        with pytest.raises(IllFormedCase):
            reference_from_dict(bad)


def test_without_a_provider_references_read_as_their_locators(cases):
    case = small_case(cases)
    [read] = cases.references_of(case.element("Sn1"))
    assert (read.label, read.text, read.current) == ("https://example.org/logs/save.txt#line=0,3",) * 2 + (True,)


class _Library(ReferenceProvider):
    def resolve(self, reference):
        return "saved 3 files offline"

    def is_current(self, reference):
        return reference != R

    def describe(self, reference):
        return "save log"


def test_an_injected_provider_reads_the_references():
    cases = AssuranceCases(InMemoryCaseStore(), references=_Library())
    case = small_case(cases)
    [read] = cases.references_of(case.element("Sn1"))
    assert (read.reference, read.label, read.text, read.current) == (EVIDENCE, "save log", "saved 3 files offline",
                                                                     True)
    case = cases.edit("subject-1", lambda e: e.update_element("G1", references=[R]))
    assert [r.current for r in cases.references_of(case.element("G1"))] == [False]
