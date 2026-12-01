"""POST /references/captured: ReferenceLibrary.store_captured_evidence (quote key only, build log #153). The local
client captured the item (ran git, ran the command, read the agent's session log); an agent token can't store one."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

from planning_system.contract import Principal

from .command import WriteCommand
from .permissions import CanSubmitUserQuote, Permission


@dataclass(frozen=True)
class StoreCapturedEvidence(WriteCommand):
    origin: str
    text: str
    metadata: Mapping[str, str] = field(default_factory=dict)
    owner: str = ""

    def required_permission(self) -> Permission:
        return CanSubmitUserQuote()

    def run(self, services, principal: Optional[Principal]) -> Any:
        return services.references.store_captured_evidence(self.origin, self.text, dict(self.metadata),
                                                           self.owner)
