"""case_quotes (build log #116): our quotes as inline assurance-case references, and our reference library as the
core's ReferenceProvider. Runs over the in-process fakes."""
import pytest

from assurance_case import Reference, Selector
from planning_system.errors import Invalid
from planning_system.server.commands.fakes import fake_services
from planning_system.server.domain.case_quotes import (LINES_SYNTAX, QuoteReferenceProvider, case_reference,
                                                       citation_of, parse_reference)
from planning_system.server.domain.references import Citation


def test_a_citation_is_an_rfc_5147_line_selector_on_a_urn_source():
    reference = case_reference(Citation("ref-1", 3, 5))
    assert reference == Reference("urn:planning:reference:ref-1", Selector("FragmentSelector", "line=2,5", LINES_SYNTAX))
    assert citation_of(reference) == Citation("ref-1", 3, 5)


@pytest.mark.parametrize("item", ["[ref-1:3-5]", {"source": "urn:planning:reference:ref-1",
                                                  "selector": {"type": "FragmentSelector", "value": "line=2,5"}},
                                  '{"source": "urn:planning:reference:ref-1", "selector": '
                                  '{"type": "FragmentSelector", "value": "line=2,5"}}'])
def test_a_reference_is_written_as_json_or_the_citation_shorthand(item):
    assert citation_of(parse_reference(item)) == Citation("ref-1", 3, 5)


@pytest.mark.parametrize("item", ["ref-1", {"source": "https://example.org/x"}, {"source": "urn:planning:reference:r"},
                                  {"source": "urn:planning:reference:r", "selector": {"type": "XPathSelector",
                                                                                     "value": "/a"}},
                                  {"source": "urn:planning:reference:r", "quote": "copied"}, "{not json"])
def test_anything_else_is_refused(item):
    with pytest.raises(Invalid):
        parse_reference(item)


def test_the_provider_loads_the_quote_and_knows_when_it_was_superseded():
    services = fake_services()
    old = services.references.store_user_exchange("s-1", "Use 72 hours.", "How long?", "2026-11-30T17:00:01+00:00")
    provider = QuoteReferenceProvider(services.references)
    reference = case_reference(Citation(old.id, 2, 2))
    assert (provider.resolve(reference), provider.describe(reference), provider.is_current(reference)) == (
        "Use 72 hours.", f"[{old.id}:2-2]", True)
    assert provider.is_current(Reference("urn:planning:reference:missing")) is False
