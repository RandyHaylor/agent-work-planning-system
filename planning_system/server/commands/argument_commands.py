"""The GSN argument commands (05-spec-gsn-node-tree.md, build log #124): submit a node (draft, then submit), read the
project's argument, add / remove a hand link. The node tree is the argument; elements are written as content
(content_submission)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from assurance_case import RelationshipType, reference_to_dict
from planning_system.contract import Invalid, Principal

from .command import ReadCommand, WriteCommand
from .content_submission import project_of
from .permissions import CanEditArgument, CanReadNode, Permission
from .supersede_flow import open_quote_checks

GSN_MODEL = ("GSN (Goal Structuring Notation), GSN Community Standard v3, SCSC Assurance Case Working Group, "
             "CC BY 4.0, https://scsc.uk/gsn")


@dataclass(frozen=True)
class SubmittedNode:
    node_id: int
    review_ids: tuple[str, ...]      # one per part that was a draft
    message: str


@dataclass(frozen=True)
class ElementView:
    id: str
    node_id: int
    type: str
    statement: str
    references: tuple[dict, ...]     # {reference (the inline JSON), label, current, quote}: the quotes loaded
    undeveloped: bool
    defeated: bool
    supported_by: tuple[str, ...]
    in_context_of: tuple[str, ...]
    challenges: tuple[str, ...]
    review: dict                     # {status, review_id, reason, draft}
    history: tuple[dict, ...]        # every review, oldest first: verdict, reason, what it judged (build log #138)


@dataclass(frozen=True)
class ArgumentView:
    project_id: int
    model: str
    elements: tuple[ElementView, ...]
    links: tuple[dict, ...]          # the hand-added links


@dataclass(frozen=True)
class SubmitNode(WriteCommand):
    """Every draft part of the node (its Goal statement, its open elements) is put up for review once."""
    node_id: int

    def required_permission(self) -> Permission:
        return CanEditArgument(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        node = services.tree.get(self.node_id)
        if not node.goal_statement.strip():
            raise Invalid(f"node {node.id} has no goal statement: every node is a GSN Goal; write its full claim "
                          f"first (`planning nodes update {node.id} --goal \"...\"`)")
        project_id = project_of(services, self.node_id)
        opened = services.case_verification.submit(project_id, self.node_id)
        for record in opened:
            citations = [c.citation for c in services.case_verification.project_citations(project_id)
                         if c.content_reference_id == record.content_reference_id]
            open_quote_checks(services, project_id, self.node_id, record.content_reference_id, citations)
        message = (f"submitted: {len(opened)} part(s) up for review" if opened
                   else "nothing changed since the last submit")
        return SubmittedNode(self.node_id, tuple(r.id for r in opened), message)


@dataclass(frozen=True)
class GetProjectArgument(ReadCommand):
    project_id: int

    def required_permission(self) -> Permission:
        return CanReadNode(self.project_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        argument = services.argument.argument(self.project_id)
        statuses = services.case_verification.statuses(argument)
        views = tuple(_element_view(services, argument, element, statuses[element.identifier],
                                    services.case_verification.history(self.project_id, element.identifier))
                      for element in argument.case.elements)
        links = tuple({"relationship": link.relationship, "source": link.source, "target": link.target}
                      for link in services.argument.links(self.project_id))
        return ArgumentView(self.project_id, GSN_MODEL, views, links)


@dataclass(frozen=True)
class LinkArgument(WriteCommand):
    """relationship: SupportedBy, InContextOf or Challenges, from source to target (a node's Goal is N<id>)."""
    project_id: int
    relationship: str
    source: str
    target: str

    def required_permission(self) -> Permission:
        return CanEditArgument(self.project_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        link = services.argument.link(self.project_id, self.relationship, self.source, self.target)
        return {"relationship": link.relationship, "source": link.source, "target": link.target}


@dataclass(frozen=True)
class UnlinkArgument(WriteCommand):
    project_id: int
    relationship: str
    source: str
    target: str

    def required_permission(self) -> Permission:
        return CanEditArgument(self.project_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        services.argument.unlink(self.project_id, self.relationship, self.source, self.target)
        return {"removed": True}


def _element_view(services, argument, element, status, history) -> ElementView:
    case = argument.case

    def targets(kind):
        return tuple(r.target for r in case.relationships if r.relationship_type == kind
                     and r.source == element.identifier)
    quotes = services.quotes
    references = tuple({"reference": reference_to_dict(r), "label": quotes.describe(r), "current": quotes.is_current(r),
                        "quote": quotes.resolve(r)} for r in element.references)
    return ElementView(element.identifier, argument.node_of(element.identifier), element.element_type.value,
                       element.statement, references, element.undeveloped, element.defeated,
                       targets(RelationshipType.SUPPORTED_BY), targets(RelationshipType.IN_CONTEXT_OF),
                       targets(RelationshipType.CHALLENGES),
                       {"status": status.status, "review_id": status.review_id, "reason": status.reason,
                        "draft": status.draft},
                       tuple(_history_entry(h) for h in history))


def _history_entry(entry) -> dict:
    return {"review_id": entry.review_id, "kind": entry.kind, "verdict": entry.verdict,
            "superseded": entry.superseded, "reason": entry.reason, "statement": entry.statement,
            "references": list(entry.references), "created_at": entry.created_at.isoformat(),
            "decided_at": entry.decided_at.isoformat() if entry.decided_at else None,
            "override_note": entry.override_note, "because": entry.because}


__all__ = ["GetProjectArgument", "LinkArgument", "SubmitNode", "UnlinkArgument"]
