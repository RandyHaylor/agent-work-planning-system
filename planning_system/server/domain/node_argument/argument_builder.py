"""argument_builder (private): the project's node tree -> one GSN case, built with the standalone core's CaseEditor so
the core's structure rules check it (05-spec-gsn-node-tree.md).

- the standing review task (label "review") is not part of the argument (roadmap step 5, build log #143);
- every other node is a Goal N<id> (statement: its goal statement, the title until one is written); an abandoned node's
  Goal is Defeated (user: "Abandoned = Defeated");
- every open content item with GSN fields is an element; it hangs under its `under` element or else its node's
  Goal (SupportedBy for Goal / Strategy / Solution, InContextOf for the rest);
- a main child's Goal supports its parent's Goal ("Child Goals support parent"), unless a hand-added link already
  puts something SupportedBy over it (a Strategy); side tasks (spike, requirement request, review) are linked only
  by hand ("explicit link only");
- every hand-added link;
- undeveloped is computed, never stored: a Goal or Strategy with nothing SupportedBy under it."""
from __future__ import annotations

from typing import Optional

from assurance_case import (AssuranceCase, CaseEditor, ElementType, RelationshipType, reference_from_dict)
from planning_system.server.domain.project_tree import ABANDONED, CONTENT_OPEN, REVIEW, SIDE_TASK_LABELS

from .element_naming import element_type, hanging_relationship, node_goal_id, relationship_type
from .types import PendingElement, ProjectArgument


class ArgumentBuilder:
    def __init__(self, tree, references):
        self._tree, self._references = tree, references

    def build(self, project_id: int, links, pending: Optional[PendingElement] = None) -> ProjectArgument:
        """pending: an element about to be written (checked before anything is stored); it takes the place of the
        stored element with the same id."""
        nodes = [n for n in self._tree.list_nodes(project_id) if REVIEW not in n.labels]   # not an argument (#143)
        editor = CaseEditor(AssuranceCase(f"project-{project_id}", f"project:{project_id}"))
        element_nodes, contents, hangings = {}, {}, []
        for node in nodes:
            goal = node_goal_id(node.id)
            editor = editor.add_element(goal, ElementType.GOAL, node.goal_statement.strip() or node.title)
            if node.state == ABANDONED:
                editor = editor.set_defeated(goal, True)
            element_nodes[goal] = node.id
            for item, fields, text in self._elements(node, pending):
                kind = element_type(fields.gsn_type)
                editor = editor.add_element(fields.element_id, kind, text,
                                            tuple(reference_from_dict(r) for r in fields.references))
                element_nodes[fields.element_id] = node.id
                if item is not None:
                    contents[fields.element_id] = item
                hangings.append((node, fields, kind))
        for node, fields, kind in hangings:
            parent = fields.under if fields.under in element_nodes and element_nodes[fields.under] == node.id \
                else node_goal_id(node.id)
            editor = editor.link(hanging_relationship(kind), parent, fields.element_id)
        supported_by_hand = set()
        for link in links:
            if link.source in element_nodes and link.target in element_nodes:
                kind = relationship_type(link.relationship)
                editor = editor.link(kind, link.source, link.target)
                if kind == RelationshipType.SUPPORTED_BY:
                    supported_by_hand.add(link.target)
        by_id = {node.id: node for node in nodes}
        for node in nodes:
            goal = node_goal_id(node.id)
            if node.parent_id in by_id and not (node.labels & SIDE_TASK_LABELS) and goal not in supported_by_hand:
                editor = editor.link(RelationshipType.SUPPORTED_BY, node_goal_id(node.parent_id), goal)
        return ProjectArgument(project_id, _with_undeveloped_marked(editor.case()), element_nodes, contents)

    def _elements(self, node, pending):
        """(stored item or None, fields, statement) of the node's open elements, the pending one in its place."""
        found = []
        for item in self._tree.content(node.id):
            if item.element is None or item.status != CONTENT_OPEN:
                continue
            if pending is not None and item.element.element_id in (pending.fields.element_id, pending.replaces):
                continue
            found.append((item, item.element, self._references.get(item.reference_id, follow_superseded=False).text))
        if pending is not None and pending.node_id == node.id:
            found.append((None, pending.fields, pending.statement))
        return found


def _with_undeveloped_marked(case: AssuranceCase) -> AssuranceCase:
    editor = CaseEditor(case)
    for element in case.elements:
        if element.element_type in (ElementType.GOAL, ElementType.STRATEGY) and not case.supported_by(
                element.identifier):
            editor = editor.set_undeveloped(element.identifier, True)
    return editor.case()
