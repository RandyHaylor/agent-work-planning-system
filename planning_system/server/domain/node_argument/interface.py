"""NodeArgument: the one public interface of node_argument. The node tree IS the GSN case (user 2026-11-29: "lets see
if we can have gsn BE our node tree model"): this module derives the project's argument from the tree, keeps the links
a planner adds by hand, and refuses any change whose result breaks a GSN rule. It stores no elements itself."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from .types import ArgumentLink, ProjectArgument


class NodeArgument(ABC):
    @abstractmethod
    def argument(self, project_id: int) -> ProjectArgument:
        """The project's argument as it stands. Invalid when it breaks a GSN rule (a write calls this to check its
        result before the transaction commits)."""

    @abstractmethod
    def check_element(self, project_id: int, node_id: int, fields, statement: str,
                      replaces: Optional[str] = None) -> ProjectArgument:
        """The argument with this element written to the node (in place of the stored one with its id, or with the
        id `replaces` when its id changes), checked before anything is stored. Invalid when it breaks a GSN rule or
        `under` is not an element of that node."""

    @abstractmethod
    def rename_element(self, project_id: int, old_id: str, new_id: str) -> None:
        """Every hand link naming old_id names new_id instead (the element got a new id when its type changed, build
        log #143)."""

    @abstractmethod
    def next_element_id(self, project_id: int, gsn_type: str) -> str:
        """The next free GSN-style id for that type in the project (G1, S1, Sn1, C1, A1, J1); Invalid for an
        unknown type."""

    @abstractmethod
    def link(self, project_id: int, relationship: str, source: str, target: str) -> ArgumentLink:
        """Adds a hand link (SupportedBy, InContextOf or Challenges). NotFound for an unknown end; Invalid when GSN
        does not permit it."""

    @abstractmethod
    def unlink(self, project_id: int, relationship: str, source: str, target: str) -> None:
        """NotFound when there is no such hand link."""

    @abstractmethod
    def links(self, project_id: int) -> list[ArgumentLink]: ...
