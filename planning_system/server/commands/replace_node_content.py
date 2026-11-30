"""PUT /nodes/{id}/content/{reference_id}: only the item's author (or admin, for repair) -> the new text as a new
reference superseding the old. An element keeps its id; its type, references and `under` may change (a draft again
until the node is resubmitted). A proposal stays a proposal. tags (free labels) None keeps the old item's. Build log
#86: agent reports are never overwritten by another agent; a planner adds its own note instead."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Forbidden, Invalid, NotFound, Principal
from planning_system.server.domain.access import ADMIN

from .command import WriteCommand
from .content_submission import checked_element, content_author, stored_element, stored_proposal
from .permissions import CanAddContent, Permission


@dataclass(frozen=True)
class ReplaceNodeContent(WriteCommand):
    node_id: int
    reference_id: str
    text: str
    tags: Optional[tuple[str, ...]] = None
    type: Optional[str] = None
    references: Optional[tuple] = None              # None keeps the element's references
    under: Optional[str] = None                     # None keeps where it hangs

    def required_permission(self) -> Permission:
        return CanAddContent(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        old = self._old_item(services)
        self._require_author(old, principal)
        tags = self.tags if self.tags is not None else tuple(sorted(old.tags))
        if old.element is None:
            if self.type or self.references is not None or self.under:
                raise Invalid("a proposal stays a proposal: write the GSN element with `planning content add --type`")
            checked = services.enforcement.check_content(self.text)
            content = services.tree.replace_content(self.node_id, self.reference_id, self.text, tags)
            return stored_proposal(services, self.node_id, content, checked)
        element = old.element
        fields = checked_element(
            services, self.node_id, self.text, self.type or element.gsn_type,
            self.references if self.references is not None else element.references,
            self.under if self.under is not None else element.under, element.element_id)
        content = services.tree.replace_content(self.node_id, self.reference_id, self.text, tags, fields)
        return stored_element(services, self.node_id, content)

    def _old_item(self, services):
        old = next((c for c in services.tree.content(self.node_id) if c.reference_id == self.reference_id), None)
        if old is None:
            raise NotFound(f"content {self.reference_id} on node {self.node_id}")
        return old

    @staticmethod
    def _require_author(old, principal: Principal) -> None:
        if principal.role == ADMIN or old.author == content_author(principal):
            return
        raise Forbidden(f"content {old.reference_id} was written by {old.author}; only its author may replace it: "
                        "add your own note instead (`planning content add`)")
