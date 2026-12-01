"""element_renaming: an element whose type changes gets a new id with the new type's prefix (roadmap step 5, build log
#143; "An element's id prefix changes when its type changes, or a new id is issued."). Whatever names the old id
follows the new one: the node's elements hanging under it, the hand links, its reviews (so its history stays) and its
citation rows."""
from __future__ import annotations

import dataclasses

from planning_system.server.domain.node_argument import id_prefix

from .content_submission import project_of


def id_for_type(services, node_id: int, element, new_type: str) -> str:
    """The element's id for its new type: kept when the prefix stays, else the next free id for that type."""
    if id_prefix(new_type) == id_prefix(element.gsn_type):
        return element.element_id
    return services.argument.next_element_id(project_of(services, node_id), new_type)


def follow_new_id(services, node_id: int, old_id: str, new_id: str) -> None:
    """After the element was stored under new_id: everything that named old_id names new_id."""
    for item in services.tree.content(node_id):
        if item.element is not None and item.element.under == old_id:
            text = services.references.get(item.reference_id, follow_superseded=False).text
            services.tree.replace_content(node_id, item.item, text, None,
                                          dataclasses.replace(item.element, under=new_id))
    project_id = project_of(services, node_id)
    services.argument.rename_element(project_id, old_id, new_id)
    services.case_verification.rename(project_id, old_id, new_id)
