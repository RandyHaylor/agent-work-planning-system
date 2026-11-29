"""case_editing: the steps every assurance-case command shares (build log #106). The node's case is edited through
the standalone assurance_case core. Quotes are the elements' inline references (build log #116): each passes the
same citation check as content (exists, current, in range); then the verification wrapper puts every changed element
up for review and newly cited user quotes get the all-quotes check. Reading a case loads its quotes through the quote
provider injected into the core.
Core errors become the system's: IllFormedCase -> Invalid (422), UnknownElement / CaseNotFound -> NotFound."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Iterable, Optional, Union

from assurance_case import (AssuranceCase, CaseEditor, CaseNotFound, ElementType, IllFormedCase, Reference,
                            RelationshipType, UnknownElement, reference_to_dict)
from planning_system.contract import Invalid, NotFound
from planning_system.server.domain.case_quotes import citation_of, parse_reference
from planning_system.server.domain.case_verification import case_subject
from planning_system.server.domain.references import citations_in, format_citation

from .content_submission import project_of
from .supersede_flow import open_quote_checks

ID_PREFIXES = {ElementType.GOAL: "G", ElementType.STRATEGY: "S", ElementType.SOLUTION: "Sn",
               ElementType.CONTEXT: "C", ElementType.ASSUMPTION: "A", ElementType.JUSTIFICATION: "J"}
_RELATIONSHIP_NAMES = {"supportedby": RelationshipType.SUPPORTED_BY, "supported_by": RelationshipType.SUPPORTED_BY,
                       "incontextof": RelationshipType.IN_CONTEXT_OF, "in_context_of": RelationshipType.IN_CONTEXT_OF,
                       "challenges": RelationshipType.CHALLENGES}


@dataclass(frozen=True)
class ElementView:
    id: str
    type: str
    statement: str
    references: tuple[dict, ...]     # {reference (the inline JSON), label, current, quote}: the quotes loaded
    undeveloped: bool
    defeated: bool
    supported_by: tuple[str, ...]
    in_context_of: tuple[str, ...]
    challenges: tuple[str, ...]
    review: dict                     # {status, review_id, reason}: the element's current verification


@dataclass(frozen=True)
class CaseView:
    case_id: Optional[str]
    node_id: int
    model: str
    elements: tuple[ElementView, ...]
    opened_reviews: tuple[str, ...] = ()


GSN_MODEL = ("GSN (Goal Structuring Notation), GSN Community Standard v3, SCSC Assurance Case Working Group, "
             "CC BY 4.0, https://scsc.uk/gsn")


def element_type(name: str) -> ElementType:
    for candidate in ElementType:
        if candidate.value.lower() == name.strip().lower():
            return candidate
    raise Invalid(f"unknown GSN element type {name!r}: one of {', '.join(t.value for t in ElementType)}")


def relationship_type(name: str) -> RelationshipType:
    found = _RELATIONSHIP_NAMES.get(name.strip().lower())
    if found is None:
        raise Invalid(f"unknown GSN relationship {name!r}: SupportedBy, InContextOf or Challenges")
    return found


def checked_references(services, items: Optional[Iterable[Union[str, dict]]]) -> Optional[tuple[Reference, ...]]:
    """The references as written (JSON objects or [id:a-b]), each a quote that exists, is current and is in range."""
    if items is None:
        return None
    references = tuple(parse_reference(item) for item in items)
    for reference in references:
        services.enforcement.check_content(format_citation(citation_of(reference)))
    return references


def check_statement(statement: Optional[str]) -> None:
    if statement and citations_in(statement):
        raise Invalid("a case statement holds no citations: give the quotes as the element's references")


def next_identifier(case: Optional[AssuranceCase], kind: ElementType) -> str:
    prefix, taken = ID_PREFIXES[kind], {e.identifier for e in case.elements} if case else set()
    number = 1
    while f"{prefix}{number}" in taken:
        number += 1
    return f"{prefix}{number}"


def current_case(services, node_id: int) -> Optional[AssuranceCase]:
    services.tree.get(node_id)
    return services.cases.for_subject(case_subject(node_id))


def edit_node_case(services, node_id: int, change: Callable[[CaseEditor], CaseEditor]) -> CaseView:
    before = current_case(services, node_id)
    with core_errors():
        after = services.cases.edit(case_subject(node_id), change)
    project_id = project_of(services, node_id)
    opened = services.case_verification.sync(project_id, node_id, before, after)
    cited_before = {c.reference_id for e in (before.elements if before else ()) for c in _citations(e)}
    for element in after.elements:
        new = [c for c in _citations(element) if c.reference_id not in cited_before]
        if new:
            open_quote_checks(services, project_id, node_id, f"{after.identifier}#{element.identifier}", new)
    return case_view(services, node_id, after, tuple(r.id for r in opened))


def _citations(element) -> list:
    return [citation_of(r) for r in element.references]


def case_view(services, node_id: int, case: Optional[AssuranceCase], opened: tuple[str, ...] = ()) -> CaseView:
    if case is None:
        return CaseView(None, node_id, GSN_MODEL, ())
    statuses = services.case_verification.statuses(case)
    return CaseView(case.identifier, node_id, GSN_MODEL,
                    tuple(_element_view(services, case, e, statuses) for e in case.elements), opened)


def _element_view(services, case, element, statuses) -> ElementView:
    def targets(kind):
        return tuple(r.target for r in case.relationships if r.relationship_type == kind
                     and r.source == element.identifier)
    status = statuses[element.identifier]
    references = tuple({"reference": reference_to_dict(r.reference), "label": r.label, "current": r.current,
                        "quote": r.text} for r in services.cases.references_of(element))
    return ElementView(element.identifier, element.element_type.value, element.statement, references,
                       element.undeveloped, element.defeated, targets(RelationshipType.SUPPORTED_BY),
                       targets(RelationshipType.IN_CONTEXT_OF), targets(RelationshipType.CHALLENGES),
                       {"status": status.status, "review_id": status.review_id, "reason": status.reason})


@contextmanager
def core_errors():
    try:
        yield
    except IllFormedCase as error:
        raise Invalid(str(error)) from error
    except (UnknownElement, CaseNotFound) as error:
        raise NotFound(str(error)) from error
