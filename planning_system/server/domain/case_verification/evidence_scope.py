"""evidence_scope (private): what one element is checked against, read only from what is DIRECTLY SupportedBy it, as
in GSN where every link is element-to-element (build log #134; user 2026-11-30: "a Goal is judged on what's directly
under it (child Goals + its Solutions), not all evidence below"):
- references: the element's own (inline in the case, build log #116) and those of the Solutions directly under it;
- relied-on claims: the Goals and Strategies directly under it, shown by statement (each is reviewed on its own).
A defeated element supports nothing. A Strategy is treated like a Goal (agent interpretation)."""
from __future__ import annotations

from assurance_case import AssuranceCase, Element, ElementType, Reference
from planning_system.server.domain.case_quotes import citation_of
from planning_system.server.domain.references import Citation

_CLAIMS = (ElementType.GOAL, ElementType.STRATEGY)


def own_citations(element: Element) -> list[Citation]:
    return [citation_of(r) for r in element.references]


def evidence_references(case: AssuranceCase, element: Element) -> tuple[Reference, ...]:
    found = list(element.references)
    for solution in _direct_support(case, element, (ElementType.SOLUTION,)):
        found += solution.references
    return tuple(dict.fromkeys(found))


def evidence_in_scope(case: AssuranceCase, element: Element) -> tuple[Citation, ...]:
    return tuple(citation_of(r) for r in evidence_references(case, element))


def relied_on_claims(case: AssuranceCase, element: Element) -> tuple[str, ...]:
    """The Goals and Strategies directly under it, one line each: '<id> (<type>) <statement>'."""
    return tuple(f"{c.identifier} ({c.element_type.value}) {c.statement}"
                 for c in _direct_support(case, element, _CLAIMS))


def directly_supported_ids(case: AssuranceCase, element: Element) -> set[str]:
    """Everything in its direct scope: the Solutions, Goals and Strategies directly SupportedBy it."""
    return {c.identifier for c in _direct_support(case, element, (ElementType.SOLUTION,) + _CLAIMS)}


def _direct_support(case: AssuranceCase, element: Element, types) -> list[Element]:
    return [c for c in case.supported_by(element.identifier) if not c.defeated and c.element_type in types]
