"""Contract tests for citation_enforcement, run against [fake, real]. The check is citation hygiene only: whether
text is backed by what it cites is the reviewer's call, never a rule keyed on a label the writer picks (#106)."""
import pytest

from planning_system.contract import Invalid
from planning_system.server.domain.citation_enforcement import CitationEnforcementService
from planning_system.server.domain.citation_enforcement.fakes import FakeCitationEnforcement
from planning_system.server.domain.references.fakes import FakeReferenceLibrary, InMemoryReferenceStorage
from planning_system.server.domain.references.types import Reference

FIVE_LINES = "one\ntwo\nthree\nfour\nfive"


@pytest.fixture
def library():
    storage = InMemoryReferenceStorage()
    for ref_id, origin in [("ref-user", "user_exchange"), ("ref-reply", "proposal_response"),
                           ("ref-doc", "document"), ("ref-node", "node"), ("tmp-doc", "document")]:
        storage.save(Reference(ref_id, origin, FIVE_LINES, f"sha-{ref_id}"))
    storage.save(Reference("ref-old", "document", FIVE_LINES, "sha-old", superseded_by="ref-doc"))
    return FakeReferenceLibrary(storage)


@pytest.fixture(params=["fake", "real"])
def gate(request, library):
    if request.param == "fake":
        return FakeCitationEnforcement(library)
    return CitationEnforcementService(library)


def rejects(gate, text, *fragments):
    with pytest.raises(Invalid) as error:
        gate.check_content(text)
    for fragment in fragments:
        assert fragment in str(error.value), (fragment, str(error.value))
    return str(error.value)


@pytest.mark.parametrize("text", ["Use X [ref-user:1-2]", "It does X [ref-doc:1-1]", "As decided [ref-node:1-1]",
                                  "Open question: which store?", "ASK USER: retention period"])
def test_any_origin_or_no_citation_passes_the_write(gate, text):
    """No origin rule: which evidence a claim needs is judged by the reviewer."""
    gate.check_content(text)


def test_the_citations_found_are_returned(gate):
    checked = gate.check_content("Use 72 hours [ref-user:2-3] and [ref-doc:1-1]")
    assert [c.reference_id for c in checked.citations] == ["ref-user", "ref-doc"]


def test_bad_citations_are_all_reported_in_one_message(gate):
    message = rejects(gate, "x [ref-nope:1-1] [ref-old:1-1] [ref-user:0-3] [ref-user:5-2] [ref-user:4-9]",
                      "ref-nope", "does not exist", "superseded by ref-doc", "cite ref-doc", "0-3", "5-2", "4-9", "1-5")
    assert message.count(";") >= 4


def test_unknown_temp_cache_id_says_cite_it_first(gate):
    rejects(gate, "x [tmp-unknown:1-1]", "tmp-unknown", "temp cache", "planning cite")


def test_a_cited_temp_item_keeps_its_tmp_id_and_is_valid(gate):
    assert gate.check_content("x [tmp-doc:1-1]")


def test_malformed_citation_like_text(gate):
    rejects(gate, "see [ref-x:12]", 'malformed citation "[ref-x:12]"', "[reference-id:start-end]")


@pytest.mark.parametrize("title", ["", "   ", "x" * 51, "cache [ref-doc:1-1]", "We use a cache.", "Why?"])
def test_bad_titles(gate, title):
    with pytest.raises(Invalid):
        gate.check_title(title)


def test_good_title(gate):
    gate.check_title("vendor placement")
    gate.check_title("x" * 50)
