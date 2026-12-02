"""Fakes of the prompt_builder interfaces (build log #11). Consumers test against these.

The fake guidance service takes its role map and injections in memory and composes with
the copied tool's catalog and the shipped task-preset files, so it behaves like the real one
without the role-map and injection file readers.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from planning_system.errors import NotFound
from .ai_prompt_builder.local_web_server import RuleBuilderSession, start_server
from .ai_prompt_builder.rule_catalog import RuleCatalog
from .guidance_interface import GuidanceEditorLauncher, GuidanceService
from .guidance_types import EditorSession, GuidanceRole, RoleGuidance
from .planning_levels import planning_level_names
from .role_guidance import TaskGuidanceAssembler
from .task_presets import PresetChoice, PresetDescriptions, TaskPresetDefaults


class FakeGuidanceService(GuidanceService):
    def __init__(self, preset_folder: Path, role_presets: dict[str, str], injections: list[dict]):
        self.preset_folder = Path(preset_folder)
        self.role_presets = dict(role_presets)
        self.injections = list(injections)  # [{"applies_to": [...], "text": "..."}]
        self.assembler = TaskGuidanceAssembler(TaskPresetDefaults(), PresetDescriptions())

    def _catalog(self) -> RuleCatalog:
        return RuleCatalog(user_folder=self.preset_folder)

    def _role_preset(self, role: GuidanceRole) -> str:
        if role not in self.role_presets:
            raise NotFound(f"no guidance role '{role}'")
        return self.role_presets[role]

    def guidance_for(self, role: GuidanceRole, node_preset: Optional[str] = None,
                     labels: Iterable[str] = ()) -> RoleGuidance:
        blocks = [i["text"] for i in self.injections if role in i["applies_to"]]
        return self.assembler.guidance(self._catalog(), role, self._role_preset(role), blocks, node_preset, labels)

    def preset_choice(self, role: GuidanceRole, node_preset: Optional[str] = None,
                      labels: Iterable[str] = ()) -> PresetChoice:
        return self.assembler.choice(self._catalog(), role, self._role_preset(role), node_preset, labels)

    def preset_names(self) -> tuple[str, ...]:
        return tuple(p["name"] for p in self._catalog().list_presets())

    def templates(self) -> dict:
        return {"rolePresets": dict(self.role_presets), "presets": self._catalog().list_presets(),
                "descriptions": self.assembler.descriptions.all()}

    def rules(self) -> list:
        return self._catalog().list_categories()

    def planning_levels(self) -> tuple[str, ...]:
        return planning_level_names(self.rules())


class FakeGuidanceEditor(GuidanceEditorLauncher):
    """Starts the copied server for real (it serves on its own thread); call shutdown() when done."""

    def __init__(self, store_folder: Path):
        self.store_folder = Path(store_folder)
        self.server = None

    def launch(self) -> EditorSession:
        self.server = start_server(RuleBuilderSession(RuleCatalog(user_folder=self.store_folder), None, None))
        return EditorSession(url=f"http://127.0.0.1:{self.server.server_address[1]}/", store_folder=self.store_folder)

    def shutdown(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
