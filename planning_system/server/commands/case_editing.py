"""case_editing: the steps every assurance-case command shares (build log #106). The node's case is edited through
the standalone assurance_case core; written text passes the same citation check as content; then the verification
wrapper puts every changed element up for review and newly cited user quotes get the all-quotes check.
Core errors become the system's: IllFormedCase -> Invalid (422), UnknownElement / CaseNotFound -> NotFound."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Optional

from assurance_case import (AssuranceCase, CaseEditor, CaseNotFound, ElementType, IllFormedCase, RelationshipType,
                            UnknownElement)
from planning_system.contract import Invalid, NotFound
from planning_system.server.domain.case_verification import case_subject
from planning_system.server.domain.references.citation_syntax import citations_in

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
    reference: Optional[str]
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


def check_written_text(services, *texts: Optional[str]) -> None:
    for text in texts:
        if text:
            services.enforcement.check_content(text)


def check_solution_reference(reference: Optional[str]) -> None:
    if reference is not None and not citations_in(reference):
        raise Invalid("a Solution's reference is a citation of its evidence: [reference-id:start-end]")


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
    return list(citations_in(element.statement)) + list(citations_in(element.reference or ""))


def case_view(services, node_id: int, case: Optional[AssuranceCase], opened: tuple[str, ...] = ()) -> CaseView:
    if case is None:
        return CaseView(None, node_id, GSN_MODEL, ())
    statuses = services.case_verification.statuses(case)
    return CaseView(case.identifier, node_id, GSN_MODEL, tuple(_element_view(case, e, statuses) for e in case.elements),
                    opened)


def _element_view(case, element, statuses) -> ElementView:
    def targets(kind):
        return tuple(r.target for r in case.relationships if r.relationship_type == kind
                     and r.source == element.identifier)
    status = statuses[element.identifier]
    return ElementView(element.identifier, element.element_type.value, element.statement, element.reference,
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
