"""The assurance_case core's CaseStore port: InMemoryCaseStore and PostgresCaseStore (one schema-validated jsonb
document per case, build log #107) behave alike."""
import pytest

from assurance_case import AssuranceCases, ElementType, InMemoryCaseStore, Reference, RelationshipType
from planning_system.server.storage.postgres_case_store import PostgresCaseStore


@pytest.fixture(params=["fake", "real"])
def cases(request):
    if request.param == "fake":
        return AssuranceCases(InMemoryCaseStore())
    return AssuranceCases(PostgresCaseStore(request.getfixturevalue("connection")))


def test_round_trip_by_id_and_subject(cases):
    case = cases.edit("node:1", lambda e: e.add_element("G1", ElementType.GOAL, "Entries live 72 hours")
                      .add_element("Sn1", ElementType.SOLUTION, "the user's answer", 
                                    references=[Reference("urn:x:ref-1")])
                      .link(RelationshipType.SUPPORTED_BY, "G1", "Sn1").set_undeveloped("G1", True))
    assert cases.get(case.identifier) == case
    assert cases.for_subject("node:1") == case
    assert cases.for_subject("node:2") is None


def test_save_replaces_the_case(cases):
    first = cases.edit("node:1", lambda e: e.add_element("G1", ElementType.GOAL, "a"))
    second = cases.edit("node:1", lambda e: e.update_element("G1", statement="b"))
    assert second.identifier == first.identifier
    assert cases.get(first.identifier).element("G1").statement == "b"
