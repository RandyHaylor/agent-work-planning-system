"""Abstract interfaces of the prompt_builder module (build log #11: ABC, fake, hollow real)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable, Optional

from .guidance_types import EditorSession, GuidanceRole, RoleGuidance
from .task_presets import PresetChoice


class GuidanceService(ABC):
    """What the /guidance routes read. The catalog is re-read per call so website edits show at once."""

    @abstractmethod
    def guidance_for(self, role: GuidanceRole, node_preset: Optional[str] = None,
                     labels: Iterable[str] = ()) -> RoleGuidance:
        """Injections for the role, then the rules of the preset preset_choice picks (build log #171); planner,
        admin and dev manager end with the preset menu. Raises NotFound for an unknown role or preset."""

    @abstractmethod
    def preset_choice(self, role: GuidanceRole, node_preset: Optional[str] = None,
                      labels: Iterable[str] = ()) -> PresetChoice:
        """The node's preset when the role takes one (worker, dev manager) and the node names one; else the default
        from data/task-preset-defaults.json."""

    @abstractmethod
    def preset_names(self) -> tuple[str, ...]:
        """Every preset's name, shipped and user."""

    @abstractmethod
    def templates(self) -> dict:
        """{"rolePresets": {role: preset name}, "presets": [every preset, shipped and user]}."""

    @abstractmethod
    def rules(self) -> list:
        """Every category with its options."""

    @abstractmethod
    def planning_levels(self) -> tuple[str, ...]:
        """The planning level names, top down, from the shipped "Planning levels" rule (for session briefs)."""


class GuidanceEditorLauncher(ABC):
    """Starts the copied website on the server's preset folder."""

    @abstractmethod
    def launch(self) -> EditorSession: ...
