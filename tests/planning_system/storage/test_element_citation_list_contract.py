"""Build log #120 / #124: the element citation list beside the inline references, and the hand-added argument links.
The list's rows for one element are replaced as a whole; it is looked up by reference id and by project.
[the in-memory fakes, the Postgres tables with their foreign keys]."""
from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from assurance_case import reference_to_dict
from planning_system.server.domain.case_quotes import (ElementCitationStoragePort, case_reference,
                                                       element_citations)
from planning_system.server.domain.case_quotes.fakes import InMemoryElementCitationStore
from planning_system.server.domain.node_argument import ArgumentLink, ArgumentLinkStoragePort
from planning_system.server.domain.node_argument.fakes import InMemoryArgumentLinkStore
from planning_system.server.domain.project_tree.types import Node
from planning_system.server.domain.references import Citation
from planning_system.server.domain.references.types import Reference
from planning_system.server.storage import PostgresReferenceStore, PostgresTreeStore
from planning_system.server.storage.postgres_argument_link_store import PostgresArgumentLinkStore
from planning_system.server.storage.postgres_element_citation_store import PostgresElementCitationStore

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _seed(conn):
    tree = PostgresTreeStore(conn)
    for node_id, parent in ((1, None), (2, 1), (3, None)):
        tree.save(Node(node_id, parent, 0, f"n{node_id}", "build", "assigned", frozenset(), "s", T0, None, None,
                       None))
    references = PostgresReferenceStore(conn)
    for ref_id in ("ref-a", "ref-b"):
        references.save(Reference(ref_id, "user_exchange", "Q\nA one\nA two", f"sha-{ref_id}", {}))


@pytest.fixture(params=["fake", "real"])
def citations(request):
    if request.param == "fake":
        return InMemoryElementCitationStore()
    conn = request.getfixturevalue("connection")
    _seed(conn)
    return PostgresElementCitationStore(conn)


@pytest.fixture(params=["fake", "real"])
def links(request):
    if request.param == "fake":
        return InMemoryArgumentLinkStore()
    conn = request.getfixturevalue("connection")
    _seed(conn)
    return PostgresArgumentLinkStore(conn)


def rows(project_id, node_id, element_id, *cited):
    return element_citations(project_id, node_id, element_id,
                             [reference_to_dict(case_reference(Citation(*c))) for c in cited])


def test_the_postgres_stores_implement_the_ports():
    assert issubclass(PostgresElementCitationStore, ElementCitationStoragePort)
    assert issubclass(PostgresArgumentLinkStore, ArgumentLinkStoragePort)


def test_an_elements_rows_are_replaced_as_a_whole(citations):
    citations.replace(1, "G1", rows(1, 2, "G1", ("ref-a", 2, 2)))
    citations.replace(1, "Sn1", rows(1, 2, "Sn1", ("ref-a", 2, 3), ("ref-b", 2, 2)))
    assert {(r.element_id, r.citation) for r in citations.citing("ref-a")} == {
        ("G1", Citation("ref-a", 2, 2)), ("Sn1", Citation("ref-a", 2, 3))}
    citations.replace(1, "G1", rows(1, 2, "G1", ("ref-b", 3, 3)))
    assert {r.element_id for r in citations.citing("ref-a")} == {"Sn1"}
    citations.replace(1, "Sn1", [])
    assert citations.citing("ref-a") == []
    assert [(r.project_id, r.node_id, r.element_id) for r in citations.for_project(1)] == [(1, 2, "G1")]


def test_lookups_span_projects(citations):
    citations.replace(1, "G1", rows(1, 2, "G1", ("ref-a", 2, 2)))
    citations.replace(3, "G1", rows(3, 3, "G1", ("ref-a", 2, 2)))
    assert {r.project_id for r in citations.citing("ref-a")} == {1, 3}
    assert [r.project_id for r in citations.for_project(3)] == [3]


def test_postgres_refuses_a_citation_of_a_reference_that_does_not_exist(connection):
    _seed(connection)
    with pytest.raises(IntegrityError):
        PostgresElementCitationStore(connection).replace(1, "G1", rows(1, 2, "G1", ("missing", 1, 1)))


def test_hand_links_are_kept_in_order_once_each_and_removed(links):
    first, second = ArgumentLink(1, "SupportedBy", "S1", "N2"), ArgumentLink(1, "Challenges", "N3", "G1")
    links.add(first)
    links.add(second)
    links.add(first)
    links.add(ArgumentLink(3, "SupportedBy", "N3", "G1"))
    assert links.for_project(1) == [first, second]
    assert links.remove(first) is True and links.remove(first) is False
    assert links.for_project(1) == [second]
