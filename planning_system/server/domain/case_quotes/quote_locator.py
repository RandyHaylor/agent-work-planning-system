"""quote_locator: how a quote of our reference library is written as an assurance-case reference (build log #116).
A W3C Web Annotation SpecificResource (https://www.w3.org/TR/annotation-model/#specific-resources):
  {"source": "urn:planning:reference:<reference id>",
   "selector": {"type": "FragmentSelector", "conformsTo": "http://tools.ietf.org/rfc/rfc5147", "value": "line=<s>,<e>"}}
RFC 5147 line positions count the gaps between lines from 0 (https://www.rfc-editor.org/rfc/rfc5147#section-3), so
our citation [id:3-5] (1-based, inclusive lines) is "line=2,5"."""
from __future__ import annotations

import json
import re
from typing import Union

from assurance_case import CaseError, Reference, Selector, reference_from_dict
from planning_system.errors import Invalid
from planning_system.server.domain.references import Citation, parse_citation

SOURCE_PREFIX = "urn:planning:reference:"
LINES_SYNTAX = "http://tools.ietf.org/rfc/rfc5147"
_LINES = re.compile(r"line=(?P<start>\d+),(?P<end>\d+)")
SHAPE = ('{"source": "urn:planning:reference:<id>", "selector": {"type": "FragmentSelector", '
         '"conformsTo": "http://tools.ietf.org/rfc/rfc5147", "value": "line=<start-1>,<end>"}} or [id:start-end]')


def case_reference(citation: Citation) -> Reference:
    return Reference(SOURCE_PREFIX + citation.reference_id,
                     Selector("FragmentSelector", f"line={citation.start_line - 1},{citation.end_line}", LINES_SYNTAX))


def citation_of(reference: Reference) -> Citation:
    """The library citation a case reference points at; Invalid when it is not one of ours."""
    selector = reference.selector
    match = _LINES.fullmatch(selector.value) if selector and selector.type == "FragmentSelector" else None
    if not reference.source.startswith(SOURCE_PREFIX) or match is None or selector.conforms_to not in (
            None, LINES_SYNTAX):
        raise Invalid(f"not a quote of the reference library: {reference.locator()} (expected {SHAPE})")
    return Citation(reference.source[len(SOURCE_PREFIX):], int(match["start"]) + 1, int(match["end"]))


def parse_reference(item: Union[str, dict]) -> Reference:
    """One reference as a caller writes it: the JSON object (or its text), or the citation shorthand [id:a-b]."""
    if isinstance(item, str) and not item.strip().startswith("{"):
        return case_reference(parse_citation(item))
    try:
        data = json.loads(item) if isinstance(item, str) else item
        reference = reference_from_dict(data)
    except (ValueError, CaseError, TypeError) as error:
        raise Invalid(f"not a reference ({error}); expected {SHAPE}") from error
    citation_of(reference)
    return reference
