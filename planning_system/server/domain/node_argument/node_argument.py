"""NodeArgumentService: derives the project's argument (argument_builder) and keeps the hand-added links. Core errors
become the system's: IllFormedCase -> Invalid (422), UnknownElement -> NotFound (404)."""
from __future__ import annotations

import dataclasses
from contextlib import contextmanager

from assurance_case import IllFormedCase, UnknownElement
from planning_system.errors import Invalid, NotFound

from .argument_builder import ArgumentBuilder
from .element_naming import element_type, next_element_id, relationship_type
from .interface import NodeArgument
from .types import ArgumentLink, PendingElement


class NodeArgumentService(NodeArgument):
    def __init__(self, tree, references, links):
        """tree: project_tree.ProjectTree; references: references.ReferenceLibrary; links: ArgumentLinkStoragePort."""
        self._tree, self._links = tree, links
        self._builder = ArgumentBuilder(tree, references)

    def argument(self, project_id):
        with core_errors():
            return self._builder.build(project_id, self._links.for_project(project_id))

    def check_element(self, project_id, node_id, fields, statement, replaces=None):
        with core_errors():
            argument = self._builder.build(project_id, self._links.for_project(project_id),
                                           PendingElement(node_id, fields, statement, replaces))
        if fields.under is not None:
            self._check_under(argument, project_id, node_id, fields)
        return argument

    @staticmethod
    def _check_under(argument, project_id, node_id, fields):
        """Roadmap step 10: each refusal says what is wrong and what to do instead."""
        under = fields.under
        if under == fields.element_id:
            raise Invalid(f"--under {under}: an element cannot hang under itself")
        if not argument.has(under):
            raise Invalid(f"--under {under}: no open element {under} in project {project_id} "
                          f"(a node's Goal is N<node id>; see `planning content list {node_id}`)")
        other = argument.node_of(under)
        if other != node_id:
            raise Invalid(f"--under {under}: {under} is in node {other}, not node {node_id}; --under only reaches "
                          f"elements of the same node. Either write this element on node {other} "
                          f"(`planning content add {other} ... --under {under}`), or keep it on node {node_id} and "
                          f"link across nodes: `planning argument link --project {project_id} {under} <new element id> "
                          f"--as SupportedBy`")

    def next_element_id(self, project_id, gsn_type):
        kind = element_type(gsn_type)
        taken = [item.element.element_id for node in self._tree.list_nodes(project_id)
                 for item in self._tree.content(node.id) if item.element is not None]
        return next_element_id(kind, taken)

    def link(self, project_id, relationship, source, target):
        link = ArgumentLink(project_id, relationship_type(relationship).value, source, target)
        argument = self.argument(project_id)
        for end in (source, target):
            if not argument.has(end):
                raise NotFound(f"no element {end!r} in project {project_id}'s argument (a node's Goal is N<id>)")
        with core_errors():                  # checked before it is stored: Invalid when GSN does not permit it
            self._builder.build(project_id, self._links.for_project(project_id) + [link])
        self._links.add(link)
        return link

    def unlink(self, project_id, relationship, source, target):
        link = ArgumentLink(project_id, relationship_type(relationship).value, source, target)
        if not self._links.remove(link):
            raise NotFound(f"no hand-added {link.relationship} link {source} -> {target} in project {project_id}")

    def rename_element(self, project_id, old_id, new_id):
        for link in self._links.for_project(project_id):
            if old_id in (link.source, link.target):
                self._links.remove(link)
                self._links.add(dataclasses.replace(link, source=new_id if link.source == old_id else link.source,
                                                    target=new_id if link.target == old_id else link.target))

    def links(self, project_id):
        return self._links.for_project(project_id)


@contextmanager
def core_errors():
    try:
        yield
    except IllFormedCase as error:
        raise Invalid(str(error)) from error
    except UnknownElement as error:
        raise NotFound(str(error)) from error
