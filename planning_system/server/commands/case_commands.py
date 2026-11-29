"""The node assurance-case commands (GSN, build log #106): read the case, add / update / remove an element, link /
unlink two elements. Each write goes through case_editing.edit_node_case. Editing is for the project's planner or
admin (CanEditCase); reading follows the node."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from assurance_case import RelationshipType
from planning_system.contract import Principal

from .case_editing import (case_view, check_solution_reference, check_written_text, current_case, edit_node_case,
                           element_type, next_identifier, relationship_type)
from .command import ReadCommand, WriteCommand
from .permissions import CanEditCase, CanReadNode, Permission


@dataclass(frozen=True)
class GetNodeCase(ReadCommand):
    node_id: int

    def required_permission(self) -> Permission:
        return CanReadNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        return case_view(services, self.node_id, current_case(services, self.node_id))


@dataclass(frozen=True)
class AddCaseElement(WriteCommand):
    """type: a GSN element type. supports: the Goal/Strategy it is SupportedBy-linked under; in_context_of: the
    Goal/Strategy it is InContextOf-linked to. element_id: optional; else the next free GSN-style id (G1, S1, Sn1,
    C1, A1, J1)."""
    node_id: int
    type: str
    statement: str
    element_id: Optional[str] = None
    reference: Optional[str] = None
    supports: Optional[str] = None
    in_context_of: Optional[str] = None
    undeveloped: bool = False

    def required_permission(self) -> Permission:
        return CanEditCase(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        kind = element_type(self.type)
        check_solution_reference(self.reference)
        check_written_text(services, self.statement, self.reference)
        new_id = self.element_id or next_identifier(current_case(services, self.node_id), kind)
        return edit_node_case(services, self.node_id, lambda editor: self._placed(
            editor.add_element(new_id, kind, self.statement, self.reference), new_id))

    def _placed(self, editor, new_id):
        if self.undeveloped:
            editor = editor.set_undeveloped(new_id, True)
        if self.supports:
            editor = editor.link(RelationshipType.SUPPORTED_BY, self.supports, new_id)
        if self.in_context_of:
            editor = editor.link(RelationshipType.IN_CONTEXT_OF, self.in_context_of, new_id)
        return editor


@dataclass(frozen=True)
class UpdateCaseElement(WriteCommand):
    node_id: int
    element_id: str
    statement: Optional[str] = None
    reference: Optional[str] = None
    undeveloped: Optional[bool] = None
    defeated: Optional[bool] = None

    def required_permission(self) -> Permission:
        return CanEditCase(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        check_solution_reference(self.reference)
        check_written_text(services, self.statement, self.reference)
        return edit_node_case(services, self.node_id, self._change)

    def _change(self, editor):
        editor = editor.update_element(self.element_id, self.statement, self.reference)
        if self.undeveloped is not None:
            editor = editor.set_undeveloped(self.element_id, self.undeveloped)
        if self.defeated is not None:
            editor = editor.set_defeated(self.element_id, self.defeated)
        return editor


@dataclass(frozen=True)
class RemoveCaseElement(WriteCommand):
    node_id: int
    element_id: str

    def required_permission(self) -> Permission:
        return CanEditCase(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        return edit_node_case(services, self.node_id, lambda editor: editor.remove_element(self.element_id))


@dataclass(frozen=True)
class LinkCaseElements(WriteCommand):
    """relationship: SupportedBy, InContextOf or Challenges, from source to target."""
    node_id: int
    relationship: str
    source: str
    target: str

    def required_permission(self) -> Permission:
        return CanEditCase(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        kind = relationship_type(self.relationship)
        return edit_node_case(services, self.node_id, lambda editor: editor.link(kind, self.source, self.target))


@dataclass(frozen=True)
class UnlinkCaseElements(WriteCommand):
    node_id: int
    relationship: str
    source: str
    target: str

    def required_permission(self) -> Permission:
        return CanEditCase(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        kind = relationship_type(self.relationship)
        return edit_node_case(services, self.node_id, lambda editor: editor.unlink(kind, self.source, self.target))


__all__ = ["AddCaseElement", "GetNodeCase", "LinkCaseElements", "RemoveCaseElement", "UnlinkCaseElements",
           "UpdateCaseElement"]
