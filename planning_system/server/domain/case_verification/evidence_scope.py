"""evidence_scope (private): which citations one element is checked against.
- citations written in the element's own statement;
- a Solution's own reference;
- the reference and statement citations of every Solution reached through SupportedBy, never through a defeated
  element (a defeated element supports nothing)."""
from __future__ import annotations

from assurance_case import AssuranceCase, Element, ElementType
from planning_system.server.domain.references import Citation
from planning_system.server.domain.references.citation_syntax import citations_in


def own_citations(element: Element) -> list[Citation]:
    return list(citations_in(element.statement)) + list(citations_in(element.reference or ""))


def evidence_in_scope(case: AssuranceCase, element: Element) -> tuple[Citation, ...]:
    found = own_citations(element)
    for solution in _supporting_solutions(case, element):
        found += own_citations(solution)
    return tuple(dict.fromkeys(found))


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
