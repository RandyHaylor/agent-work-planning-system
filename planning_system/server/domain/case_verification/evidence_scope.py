"""evidence_scope (private): what one element is checked against, read from what is SupportedBy it, as in GSN where
every link is element-to-element (build log #134; user 2026-11-30: "a Goal is judged on what's directly under it
(child Goals + its Solutions), not all evidence below"):
- references: the element's own (inline in the case, build log #116) and those of the Solutions under it;
- relied-on claims: the Goals and Strategies under it, shown by statement (each is reviewed on its own);
- context: the Context / Assumption / Justification InContextOf it (argument check only, build log #141).
"Under it" is direct, except that it reaches through a Strategy to what is under that Strategy: a Strategy is a step
of the argument, not a claim (build log #141, agent interpretation; user 2026-12-01: "a high-level Goal is backed by
the Goals/Strategy under it"). A defeated element supports nothing.
Which check an element gets is read from its structure (build log #141; user 2026-12-01: "Yes, two checks"): the
argument check when anything is SupportedBy it, else the evidence check."""
from __future__ import annotations

from assurance_case import AssuranceCase, Element, ElementType, Reference
from planning_system.server.domain.case_quotes import citation_of
from planning_system.server.domain.references import Citation

CHECK_EVIDENCE = "evidence"      # "does the quote say this?"
CHECK_ARGUMENT = "argument"      # "do the elements under it together support this claim?"

_CLAIMS = (ElementType.GOAL, ElementType.STRATEGY)
_CONTEXTS = (ElementType.CONTEXT, ElementType.ASSUMPTION, ElementType.JUSTIFICATION)


def own_citations(element: Element) -> list[Citation]:
    return [citation_of(r) for r in element.references]


def check_for(case: AssuranceCase, element: Element) -> str:
    return CHECK_ARGUMENT if _supporting(case, element) else CHECK_EVIDENCE


def evidence_references(case: AssuranceCase, element: Element) -> tuple[Reference, ...]:
    found = list(element.references)
    for solution in _under(case, element, (ElementType.SOLUTION,)):
        found += solution.references
    return tuple(dict.fromkeys(found))


def evidence_in_scope(case: AssuranceCase, element: Element) -> tuple[Citation, ...]:
    return tuple(citation_of(r) for r in evidence_references(case, element))


def relied_on_claims(case: AssuranceCase, element: Element) -> tuple[str, ...]:
    """The Goals and Strategies under it, one line each: '<id> (<type>) <statement>', or '<id> (<type>, under S1)
    <statement>' when reached through Strategy S1."""
    return tuple(_line(c, via) for c, via in _under_with_route(case, element) if c.element_type in _CLAIMS)


def context_lines(case: AssuranceCase, element: Element) -> tuple[str, ...]:
    """The Context / Assumption / Justification InContextOf it, one line each."""
    return tuple(_line(c, None) for c in case.in_context_of(element.identifier)
                 if not c.defeated and c.element_type in _CONTEXTS)


def directly_supported_ids(case: AssuranceCase, element: Element) -> set[str]:
    """Everything it is judged on: the Solutions, Goals and Strategies under it."""
    return {c.identifier for c in _under(case, element, (ElementType.SOLUTION,) + _CLAIMS)}


def context_ids(case: AssuranceCase, element: Element) -> set[str]:
    """The Context / Assumption / Justification InContextOf it (build log #143: a change to one re-reviews it)."""
    return {c.identifier for c in case.in_context_of(element.identifier)
            if not c.defeated and c.element_type in _CONTEXTS}


def _under(case, element, types) -> list[Element]:
    return [c for c, _ in _under_with_route(case, element) if c.element_type in types]


def _under_with_route(case, element, via=None, seen=None) -> list[tuple[Element, str | None]]:
    seen = set() if seen is None else seen
    found = []
    for child in _supporting(case, element):
        if child.identifier in seen:
            continue
        seen.add(child.identifier)
        found.append((child, via))
        if child.element_type == ElementType.STRATEGY:
            found += _under_with_route(case, child, child.identifier, seen)
    return found


def _supporting(case, element) -> list[Element]:
    return [c for c in case.supported_by(element.identifier) if not c.defeated]


def _line(element: Element, via) -> str:
    kind = element.element_type.value + (f", under {via}" if via else "")
    return f"{element.identifier} ({kind}) {element.statement}"
