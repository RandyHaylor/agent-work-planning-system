"""Build log #120: the case citation list beside the inline references. Every case save rewrites the case's rows,
so the list always matches the elements' inline references; it is looked up by reference id and by subject.
[the in-memory fake, the Postgres table with its foreign keys]."""
import pytest
from sqlalchemy.exc import IntegrityError

from assurance_case import AssuranceCases, ElementType, InMemoryCaseStore, RelationshipType
from planning_system.server.domain.case_quotes import (CaseCitationStoragePort, CitationListedCaseStore,
                                                       case_reference, element_citations)
from planning_system.server.domain.case_quotes.fakes import InMemoryCaseCitationStore
from planning_system.server.domain.references import Citation
from planning_system.server.domain.references.types import Reference
from planning_system.server.storage import PostgresReferenceStore
from planning_system.server.storage.postgres_case_citation_store import PostgresCaseCitationStore
from planning_system.server.storage.postgres_case_store import PostgresCaseStore


@pytest.fixture(params=["fake", "real"])
def world(request):
    if request.param == "fake":
        citations = InMemoryCaseCitationStore()
        return AssuranceCases(CitationListedCaseStore(InMemoryCaseStore(), citations)), citations
    conn = request.getfixturevalue("connection")
    references = PostgresReferenceStore(conn)
    for ref_id in ("ref-a", "ref-b"):
        references.save(Reference(ref_id, "user_exchange", "Q\nA one\nA two", f"sha-{ref_id}", {}))
    citations = PostgresCaseCitationStore(conn)
    return AssuranceCases(CitationListedCaseStore(PostgresCaseStore(conn), citations)), citations


def quote(ref_id, start=2, end=2):
    return case_reference(Citation(ref_id, start, end))


def assert_list_matches(cases, citations, subject):
    case = cases.for_subject(subject)
    assert sorted(citations.for_subjects([subject]), key=repr) == sorted(element_citations(case), key=repr)


def test_the_postgres_store_implements_the_port():
    assert issubclass(PostgresCaseCitationStore, CaseCitationStoragePort)


def test_the_list_matches_the_inline_references_after_every_edit(world):
    cases, citations = world
    cases.edit("node:1", lambda e: e.add_element("G1", ElementType.GOAL, "Entries live 72 hours",
                                                 references=[quote("ref-a")]))
    assert_list_matches(cases, citations, "node:1")
    cases.edit("node:1", lambda e: e.add_element("Sn1", ElementType.SOLUTION, "the answer",
                                                 references=[quote("ref-a", 2, 3), quote("ref-b")]))
    assert_list_matches(cases, citations, "node:1")
    cases.edit("node:1", lambda e: e.link(RelationshipType.SUPPORTED_BY, "G1", "Sn1"))
    assert_list_matches(cases, citations, "node:1")
    cases.edit("node:1", lambda e: e.update_element("G1", references=[quote("ref-b", 3, 3)]))
    assert_list_matches(cases, citations, "node:1")
    assert {(r.element_id, r.citation) for r in citations.citing("ref-a")} == {("Sn1", Citation("ref-a", 2, 3))}
    cases.edit("node:1", lambda e: e.unlink(RelationshipType.SUPPORTED_BY, "G1", "Sn1").remove_element("Sn1"))
    assert_list_matches(cases, citations, "node:1")
    assert citations.citing("ref-a") == []
    assert [(r.subject, r.element_id) for r in citations.citing("ref-b")] == [("node:1", "G1")]


def test_lookups_by_reference_and_subject_span_cases(world):
    cases, citations = world
    one = cases.edit("node:1", lambda e: e.add_element("G1", ElementType.GOAL, "a", references=[quote("ref-a")]))
    cases.edit("node:2", lambda e: e.add_element("G1", ElementType.GOAL, "b", references=[quote("ref-a")]))
    assert {r.subject for r in citations.citing("ref-a")} == {"node:1", "node:2"}
    assert [(r.case_id, r.element_id) for r in citations.for_subjects(["node:1"])] == [(one.identifier, "G1")]
    assert citations.for_subjects([]) == []


def test_postgres_refuses_a_citation_of_a_reference_that_does_not_exist(connection):
    cases = AssuranceCases(CitationListedCaseStore(PostgresCaseStore(connection),
                                                   PostgresCaseCitationStore(connection)))
    with pytest.raises(IntegrityError):
        cases.edit("node:1", lambda e: e.add_element("G1", ElementType.GOAL, "a", references=[quote("missing")]))
