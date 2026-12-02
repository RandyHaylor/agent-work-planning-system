"""role_guidance: role -> preset -> composed guidance text, using the copied tool's own compose code.

Files are re-read on every call so edits made on the website show at once (no restart).
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from planning_system.errors import NotFound
from ..ai_prompt_builder import ruleset
from ..ai_prompt_builder.rule_catalog import RuleCatalog, SHIPPED_DATA_FOLDER, read_json
from ..guidance_interface import GuidanceService
from ..guidance_types import GuidanceRole, RoleGuidance
from ..planning_levels import planning_level_names
from ..task_presets import (ROLES_THAT_CHOOSE_PRESETS, PresetChoice, PresetDescriptions, TaskPresetDefaults,
                            choose_preset, preset_menu_block, task_ruleset_source)

ROLE_PRESETS_FILE = SHIPPED_DATA_FOLDER / "role-presets.json"
SESSION_INJECTIONS_FILE = SHIPPED_DATA_FOLDER / "session-injections.json"
BLOCK_SEPARATOR = "\n\n"


class RolePresetMap:
    """Reads data/role-presets.json; role name -> preset name."""

    def __init__(self, path: Path = ROLE_PRESETS_FILE):
        self.path = Path(path)

    def preset_name_for(self, role: GuidanceRole) -> str:  # raises NotFound for an unknown role
        roles = self.roles()
        if role not in roles:
            raise NotFound(f"no guidance role '{role}'")
        return roles[role]

    def roles(self) -> dict[GuidanceRole, str]:
        return dict(read_json(self.path)["rolePresets"])


class SessionInjections:
    """Reads data/session-injections.json; texts whose applies_to lists the role."""

    def __init__(self, path: Path = SESSION_INJECTIONS_FILE):
        self.path = Path(path)

    def blocks_for(self, role: GuidanceRole) -> list[str]:
        return [item["text"] for item in read_json(self.path)["injections"] if role in item["applies_to"]]


class TaskGuidanceAssembler:
    """One session's guidance from its role and its node's preset (build log #171): the role's injections, then the
    chosen preset's rules (task_presets.task_ruleset_source), then for roles that write tasks the preset menu."""

    def __init__(self, defaults: TaskPresetDefaults, descriptions: PresetDescriptions):
        self.defaults = defaults
        self.descriptions = descriptions

    def choice(self, catalog: RuleCatalog, role: GuidanceRole, role_preset_name: str,
               node_preset: Optional[str], labels: Iterable[str]) -> PresetChoice:
        return choose_preset(catalog, self.defaults, role, role_preset_name, node_preset, labels)

    def guidance(self, catalog: RuleCatalog, role: GuidanceRole, role_preset_name: str, injection_blocks: list[str],
                 node_preset: Optional[str], labels: Iterable[str]) -> RoleGuidance:
        role_preset = catalog.find_preset(role_preset_name)
        if role_preset is None:
            raise NotFound(f"no preset '{role_preset_name}' for role '{role}'")
        choice = self.choice(catalog, role, role_preset_name, node_preset, labels)
        source = task_ruleset_source(catalog.find_preset(choice.preset), role_preset)
        blocks = injection_blocks + [ruleset.compose_prompt_text(catalog, ruleset.new_ruleset(catalog, source))]
        if role in ROLES_THAT_CHOOSE_PRESETS:
            blocks.append(preset_menu_block(catalog, self.descriptions.all(), self.defaults))
        return RoleGuidance(role=role, template=choice.preset, text=BLOCK_SEPARATOR.join(blocks),
                            preset_source=choice.source, preset_reason=choice.reason)


class GuidanceComposer(GuidanceService):
    """Injections for the role, then catalog.find_preset -> new_ruleset -> compose_prompt_text."""

    def __init__(self, catalog: RuleCatalog, role_map: RolePresetMap, injections: SessionInjections,
                 assembler: Optional[TaskGuidanceAssembler] = None):
        self.catalog = catalog
        self.role_map = role_map
        self.injections = injections
        self.assembler = assembler or TaskGuidanceAssembler(TaskPresetDefaults(), PresetDescriptions())

    def _fresh_catalog(self) -> RuleCatalog:
        return RuleCatalog(user_folder=self.catalog.user_folder)

    def guidance_for(self, role: GuidanceRole, node_preset: Optional[str] = None,
                     labels: Iterable[str] = ()) -> RoleGuidance:
        return self.assembler.guidance(self._fresh_catalog(), role, self.role_map.preset_name_for(role),
                                       self.injections.blocks_for(role), node_preset, labels)

    def preset_choice(self, role: GuidanceRole, node_preset: Optional[str] = None,
                      labels: Iterable[str] = ()) -> PresetChoice:
        return self.assembler.choice(self._fresh_catalog(), role, self.role_map.preset_name_for(role),
                                     node_preset, labels)

    def preset_names(self) -> tuple[str, ...]:
        return tuple(p["name"] for p in self._fresh_catalog().list_presets())

    def templates(self) -> dict:
        return {"rolePresets": self.role_map.roles(), "presets": self._fresh_catalog().list_presets(),
                "descriptions": self.assembler.descriptions.all()}

    def rules(self) -> list:
        return self._fresh_catalog().list_categories()

    def planning_levels(self) -> tuple[str, ...]:
        return planning_level_names(self.rules())
