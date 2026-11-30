"""evidence_scope (private): which references one element is checked against.
- the element's own references (inline in the case, build log #116);
- the references of every Solution reached through SupportedBy, never through a defeated element (a defeated element
  supports nothing)."""
from __future__ import annotations

from assurance_case import AssuranceCase, Element, ElementType, Reference
from planning_system.server.domain.case_quotes import citation_of
from planning_system.server.domain.references import Citation


def own_citations(element: Element) -> list[Citation]:
    return [citation_of(r) for r in element.references]


def evidence_references(case: AssuranceCase, element: Element) -> tuple[Reference, ...]:
    found = list(element.references)
    for solution in _supporting_solutions(case, element):
        found += solution.references
    return tuple(dict.fromkeys(found))


def evidence_in_scope(case: AssuranceCase, element: Element) -> tuple[Citation, ...]:
    return tuple(citation_of(r) for r in evidence_references(case, element))


def supporting_solution_ids(case: AssuranceCase, element: Element) -> list[str]:
    return [s.identifier for s in _supporting_solutions(case, element)]


def _supporting_solutions(case: AssuranceCase, element: Element) -> list[Element]:
    solutions, seen, stack = [], set(), [element]
    while stack:
        for child in case.supported_by(stack.pop().identifier):
            if child.identifier in seen or child.defeated:
                continue
            seen.add(child.identifier)
            if child.element_type == ElementType.SOLUTION:
                solutions.append(child)
            stack.append(child)
    return solutions
