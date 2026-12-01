"""node_content: content on a node; text stored as fixed references (superseded-by chain on edit)."""
import dataclasses

from planning_system.errors import Invalid, NotFound

from .types import CLOSED_CONTENT_STATUSES, CONTENT_OPEN, NodeContent, find_item


def check_status_change(item: NodeContent, status: str) -> None:
    """Only an open item closes, and only to resolved or withdrawn (build log #89)."""
    if status not in CLOSED_CONTENT_STATUSES:
        raise Invalid(f"status must be one of {sorted(CLOSED_CONTENT_STATUSES)}, not {status!r}")
    if item.status != CONTENT_OPEN:
        raise Invalid(f"content {item.item} is already {item.status}")


class NodeContentStore:
    def __init__(self, storage, references):
        self._storage = storage
        self._references = references

    def add(self, node_id, text, tags, author, element=None):
        self._require_node(node_id)
        reference = self._references.store_node_text(text, node_id)
        return self._storage.add_content(node_id, NodeContent(reference.id, frozenset(tags), author, element=element))

    def replace(self, node_id, item, new_text, tags=None, element=None):
        """Only the named item changes. Its old text is superseded only once no item still holds it: items with the
        same text share one reference (build log #139)."""
        old = self._item(node_id, item)
        reference = self._references.store_node_text(new_text, node_id)
        content = dataclasses.replace(old, reference_id=reference.id,
                                      tags=old.tags if tags is None else frozenset(tags),
                                      element=old.element if element is None else element)
        self._storage.replace_content(node_id, old.number, content)
        if reference.id != old.reference_id and not self._held_anywhere(old.reference_id):
            self._references.supersede(old.reference_id, reference.id)
        return content

    def set_status(self, node_id, item, status, note_reference_id):
        old = self._item(node_id, item)
        check_status_change(old, status)
        content = dataclasses.replace(old, status=status, status_note=note_reference_id)
        self._storage.replace_content(node_id, old.number, content)
        return content

    def _item(self, node_id, item):
        found = find_item(self.list(node_id), item)
        if found is None:
            raise NotFound(f"no item {item!r} on node {node_id}: name an element by its id (G1, Sn2) or a proposal "
                           "by its number (`item` in `planning content list`)")
        return found

    def _held_anywhere(self, reference_id):
        return bool(self._holders(reference_id))

    def authors_of(self, reference_id):
        return frozenset(c.author for c in self._holders(reference_id))

    def _holders(self, reference_id):
        return [c for node in self._storage.all_nodes() for c in self._storage.content(node.id)
                if c.reference_id == reference_id]

    def list(self, node_id):
        self._require_node(node_id)
        return self._storage.content(node_id)

    def _require_node(self, node_id):
        if self._storage.get(node_id) is None:
            raise NotFound(f"node {node_id}")
