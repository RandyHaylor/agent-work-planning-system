"""node_content: content on a node; text stored as fixed references (superseded-by chain on edit)."""
import dataclasses

from planning_system.errors import Invalid, NotFound

from .types import CLOSED_CONTENT_STATUSES, CONTENT_OPEN, NodeContent


def check_status_change(item: NodeContent, status: str) -> None:
    """Only an open item closes, and only to resolved or withdrawn (build log #89)."""
    if status not in CLOSED_CONTENT_STATUSES:
        raise Invalid(f"status must be one of {sorted(CLOSED_CONTENT_STATUSES)}, not {status!r}")
    if item.status != CONTENT_OPEN:
        raise Invalid(f"content {item.reference_id} is already {item.status}")


class NodeContentStore:
    def __init__(self, storage, references):
        self._storage = storage
        self._references = references

    def add(self, node_id, text, tags, author, element=None):
        self._require_node(node_id)
        reference = self._references.store_node_text(text, node_id)
        content = NodeContent(reference.id, frozenset(tags), author, element=element)
        self._storage.add_content(node_id, content)
        return content

    def replace(self, node_id, old_reference_id, new_text, tags=None, element=None):
        old = self._item(node_id, old_reference_id)
        reference = self._references.store_node_text(new_text, node_id, replaces=old_reference_id)
        content = dataclasses.replace(old, reference_id=reference.id,
                                      tags=old.tags if tags is None else frozenset(tags),
                                      element=old.element if element is None else element)
        self._storage.replace_content(node_id, old_reference_id, content)
        return content

    def set_status(self, node_id, reference_id, status, note_reference_id):
        old = self._item(node_id, reference_id)
        check_status_change(old, status)
        content = dataclasses.replace(old, status=status, status_note=note_reference_id)
        self._storage.replace_content(node_id, reference_id, content)
        return content

    def _item(self, node_id, reference_id):
        found = next((c for c in self.list(node_id) if c.reference_id == reference_id), None)
        if found is None:
            raise NotFound(f"content {reference_id} on node {node_id}")
        return found

    def list(self, node_id):
        self._require_node(node_id)
        return self._storage.content(node_id)

    def _require_node(self, node_id):
        if self._storage.get(node_id) is None:
            raise NotFound(f"node {node_id}")
