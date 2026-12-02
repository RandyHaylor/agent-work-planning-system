"""PATCH /nodes/{id}: ProjectTree.update(**fields). Opens no review (reviews are of content items).
A `preset` field names the prompt_builder preset its worker's rules come from (build log #171): it must be one of
known_presets (read from the guidance files by the route), matched without case; "" clears it to the default."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

from planning_system.contract import Invalid, Principal

from .command import WriteCommand
from .permissions import CanEditNode, Permission


@dataclass(frozen=True)
class UpdateNode(WriteCommand):
    node_id: int
    fields: Mapping[str, Any] = field(default_factory=dict)
    known_presets: tuple = ()        # every preset name; the route fills it only when `preset` is sent

    def required_permission(self) -> Permission:
        return CanEditNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        fields = dict(self.fields)
        if "title" in fields:
            services.enforcement.check_title(fields["title"])
        if "preset" in fields:
            fields["preset"] = self._known_preset(fields["preset"])
        return services.tree.update(self.node_id, **fields)

    def _known_preset(self, name: Optional[str]) -> Optional[str]:
        if not name or not name.strip():
            return None
        match = next((known for known in self.known_presets if known.lower() == name.strip().lower()), None)
        if match is None:
            raise Invalid(f"no preset '{name}'; presets: {', '.join(self.known_presets)}")
        return match
