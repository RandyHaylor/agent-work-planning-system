"""content_submission: the steps the content commands share (05-spec-gsn-node-tree.md, build log #124).

A content item written by a planner or admin is a GSN element: it must have a type ("Planners must pick a type for
each item"), its text holds no citations (quotes are its references, each checked like any citation), it hangs under
its node's Goal or another element of that node, and the argument it makes must keep every GSN rule. It is a draft:
nothing is reviewed until the planner submits the node ("Draft, then submit").
A worker writes a proposal: ordinary content, no type, its citations inline as before; the planner or admin turns it
into elements ("workers write proposals, and the planner or admin updates the real nodes"). A user quote a proposal
cites for the first time in the project gets the all-quotes check at once."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Union

from assurance_case import reference_to_dict
from planning_system.contract import Forbidden, Invalid
from planning_system.server.domain.access import ADMIN, PLANNER
from planning_system.server.domain.case_quotes import citation_of, parse_reference
from planning_system.server.domain.node_argument import element_type
from planning_system.server.domain.project_tree import REVIEW, ElementFields
from planning_system.server.domain.references import citations_in, format_citation

from .supersede_flow import open_quote_checks

ELEMENT_AUTHOR_ROLES = (PLANNER, ADMIN)
DRAFT_MESSAGE = "draft: reviewed when the node is submitted (`planning nodes submit <node>`)"
PROPOSAL_MESSAGE = "stored as a proposal; the planner or admin turns it into GSN elements"


@dataclass(frozen=True)
class StoredContent:
    item: str                          # names this item for replace / resolve / withdraw (build log #139)
    reference_id: str
    tags: frozenset
    element_id: Optional[str]          # None: a proposal
    gsn_type: Optional[str]
    message: str


def content_author(principal) -> str:
    """Who a content item records as its author (build log #86): the agent id, or the role of a plain admin."""
    return principal.agent_id or principal.role


def citer_of(principal) -> Optional[str]:
    """Whose own text a write may not cite (user 2026-12-01: "An agent can't quote its own authored node only other
    except an admin override"): the writer, matched against content authors and agent_text speakers; None for the
    admin, whose writes are the override (build log #154)."""
    return None if principal.role == ADMIN else content_author(principal)


def project_of(services, node_id: int) -> int:
    ancestors = services.tree.ancestors(node_id)
    return ancestors[0].id if ancestors else node_id


def writes_elements(principal) -> bool:
    return principal.role in ELEMENT_AUTHOR_ROLES


def require_shape(principal, gsn_type: Optional[str]) -> None:
    """A planner or admin item must name its GSN type; a worker's must not (a proposal)."""
    if writes_elements(principal) and not gsn_type:
        raise Invalid("a planner or admin item is a GSN element: give its type (--type Goal | Strategy | Solution | "
                      "Context | Assumption | Justification)")
    if not writes_elements(principal) and gsn_type:
        raise Forbidden("workers write proposals (no --type); the planner or admin writes the GSN elements")


def require_argument_node(services, node_id: int) -> None:
    """Planners and admins write no content onto the standing review task: it is not part of the argument (roadmap
    step 5, build log #143)."""
    if REVIEW in services.tree.get(node_id).labels:
        raise Forbidden(f"node {node_id} is the standing review task: it is not part of the argument and takes no "
                        "elements; write them on the node they belong to")


def checked_element(services, node_id: int, text: str, gsn_type: str,
                    references: Optional[Iterable[Union[str, dict]]], under: Optional[str],
                    element_id: Optional[str] = None, replaces: Optional[str] = None, *,
                    citer: Optional[str]) -> ElementFields:
    """The element's fields, checked before anything is stored: not on the review task, a known type, no citation in
    the text, every reference ours and current and in range and not citer's own text, and the argument with it still
    keeping every GSN rule. replaces: the element's stored id when this write gives it a new one (a type change,
    #143). citer: citer_of(principal)."""
    require_argument_node(services, node_id)
    kind = element_type(gsn_type)
    if citations_in(text):
        raise Invalid("an element's text holds no citations: give the quotes as its references (--refs)")
    parsed = tuple(parse_reference(item) for item in (references or ()))
    for reference in parsed:
        services.enforcement.check_content(format_citation(citation_of(reference)), citer)
    project_id = project_of(services, node_id)
    fields = ElementFields(element_id or services.argument.next_element_id(project_id, kind.value), kind.value,
                           tuple(reference_to_dict(r) for r in parsed), under)
    services.argument.check_element(project_id, node_id, fields, text, replaces)
    return fields


def require_well_formed(services, node_id: int) -> None:
    """The project's argument as actually stored still keeps every GSN rule (Invalid otherwise, and the request's
    transaction rolls back, so nothing is kept). checked_element checks a model of the write beforehand; this checks
    what was written (build log #139: a write that hit more items than the one named broke every read)."""
    services.argument.argument(project_of(services, node_id))


def stored_element(services, node_id: int, content) -> StoredContent:
    require_well_formed(services, node_id)
    services.case_verification.record_citations(project_of(services, node_id), node_id, content.element)
    return StoredContent(content.item, content.reference_id, content.tags, content.element.element_id,
                         content.element.gsn_type, DRAFT_MESSAGE)


def stored_proposal(services, node_id: int, content, checked) -> StoredContent:
    """checked: the CheckedCitations of the text."""
    open_quote_checks(services, project_of(services, node_id), node_id, content.reference_id, checked.citations)
    return StoredContent(content.item, content.reference_id, content.tags, None, None, PROPOSAL_MESSAGE)


def add_item(services, node_id: int, principal, text: str, tags, gsn_type: Optional[str] = None,
             references=None, under: Optional[str] = None) -> StoredContent:
    """One new item: an element (planner / admin) or a proposal (worker)."""
    require_shape(principal, gsn_type)
    if gsn_type:
        fields = checked_element(services, node_id, text, gsn_type, references, under, citer=citer_of(principal))
        return stored_element(services, node_id, services.tree.add_content(node_id, text, tags,
                                                                           content_author(principal), fields))
    if references or under:
        raise Invalid("--refs and --under belong to GSN elements (planner or admin, with --type)")
    checked = services.enforcement.check_content(text, citer_of(principal))
    return stored_proposal(services, node_id, services.tree.add_content(node_id, text, tags,
                                                                       content_author(principal)), checked)
