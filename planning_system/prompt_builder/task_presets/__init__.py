"""task_presets: which preset a session's rules come from, chosen per node (roadmap step 13, build log #171).

- TaskPresetDefaults: reads data/task-preset-defaults.json; the default preset for a role and the node's labels.
- choose_preset: the node's own preset when the role takes one, else the default.
- task_ruleset_source: the chosen preset plus the role preset's own system rules (planning-* categories) it lacks;
  a task preset's custom text (its sample request) is left out (build log #21).
- PresetDescriptions + preset_menu_block: the list of presets a planner chooses from.
Files are re-read on every call, like the rest of prompt_builder.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from planning_system.errors import NotFound
from ..ai_prompt_builder.rule_catalog import RuleCatalog, SHIPPED_DATA_FOLDER, read_json

TASK_PRESET_DEFAULTS_FILE = SHIPPED_DATA_FOLDER / "task-preset-defaults.json"
PRESET_DESCRIPTIONS_FILE = SHIPPED_DATA_FOLDER / "preset-descriptions.json"
SYSTEM_CATEGORY_PREFIX = "planning-"   # this system's own operating rules, kept whatever the task preset
SOURCE_NODE, SOURCE_DEFAULT = "node", "default"
ROLES_THAT_CHOOSE_PRESETS = ("planner", "admin", "dev_manager")   # they write tasks, so they see the menu


@dataclass(frozen=True)
class PresetChoice:
    preset: str        # the preset's name as the catalog spells it
    source: str        # "node": the node names it; "default": chosen from the role and the node's labels
    reason: str


class TaskPresetDefaults:
    """Reads data/task-preset-defaults.json."""

    def __init__(self, path: Path = TASK_PRESET_DEFAULTS_FILE):
        self.path = Path(path)

    def takes_node_preset(self, role: str) -> bool:
        return role in read_json(self.path)["rolesThatTakeANodePreset"]

    def default_for(self, role: str, labels: Iterable[str], role_preset: str) -> PresetChoice:
        data = read_json(self.path)
        if role in data["rolesThatTakeANodePreset"]:
            node_labels = set(labels)
            for rule in data.get("labelDefaults", {}).get(role, []):
                if rule["label"] in node_labels:
                    return PresetChoice(rule["preset"], SOURCE_DEFAULT,
                                        f"default for a {role} on a node labelled '{rule['label']}'")
            fallback = data.get("fallback", {}).get(role)
            if fallback:
                return PresetChoice(fallback, SOURCE_DEFAULT,
                                    f"default for a {role} on a node that names no preset and has no preset label")
        return PresetChoice(role_preset, SOURCE_DEFAULT, f"the {role} role's own preset")

    def worker_defaults_text(self) -> str:
        data = read_json(self.path)
        parts = [f"a node labelled '{rule['label']}' gets {rule['preset']}"
                 for rule in data.get("labelDefaults", {}).get("worker", [])]
        fallback = data.get("fallback", {}).get("worker")
        if fallback:
            parts.append(f"any other task {fallback}")
        return ", ".join(parts)


def choose_preset(catalog: RuleCatalog, defaults: TaskPresetDefaults, role: str, role_preset: str,
                  node_preset: Optional[str], labels: Iterable[str]) -> PresetChoice:
    """The node's preset when the role takes one and the node names one; else the default. NotFound when the
    chosen name is in no catalog."""
    if node_preset and defaults.takes_node_preset(role):
        choice = PresetChoice(node_preset, SOURCE_NODE, "the node names this preset")
    else:
        choice = defaults.default_for(role, labels, role_preset)
    preset = catalog.find_preset(choice.preset)
    if preset is None:
        raise NotFound(f"no preset '{choice.preset}' ({choice.reason})")
    return PresetChoice(preset["name"], choice.source, choice.reason)


def task_ruleset_source(task_preset: dict, role_preset: dict) -> dict:
    """What ruleset.new_ruleset composes: the role preset unchanged when it was chosen; otherwise the task preset's
    entries, then the role preset's system entries the task preset lacks, and no custom text."""
    if task_preset["name"] == role_preset["name"]:
        return task_preset
    own = {entry["categoryId"] for entry in task_preset.get("entries", [])}
    system = [entry for entry in role_preset.get("entries", [])
              if entry["categoryId"].startswith(SYSTEM_CATEGORY_PREFIX) and entry["categoryId"] not in own]
    return {"name": task_preset["name"], "entries": list(task_preset.get("entries", [])) + system,
            "customText": {"text": "", "placement": "end", "enabled": False}}


class PresetDescriptions:
    """Reads data/preset-descriptions.json; preset name -> one line."""

    def __init__(self, path: Path = PRESET_DESCRIPTIONS_FILE):
        self.path = Path(path)

    def all(self) -> dict[str, str]:
        return dict(read_json(self.path)["descriptions"])


def preset_menu_block(catalog: RuleCatalog, descriptions: dict[str, str], defaults: TaskPresetDefaults) -> str:
    """The block a planner reads to choose each task's preset."""
    lines = ["Task presets: each task's worker gets the rules of its node's preset. When you write a task, choose the "
             "preset that fits its kind of work: `planning nodes update NODE --preset \"<name>\"` (`--preset \"\"` "
             f"goes back to the default). With none set, {defaults.worker_defaults_text()}. "
             "`planning nodes preset NODE` shows which one a worker there gets and why. Presets:"]
    for preset in catalog.list_presets():
        description = descriptions.get(preset["name"], "")
        lines.append(f"- {preset['name']}" + (f": {description}" if description else ""))
    return "\n".join(lines)
