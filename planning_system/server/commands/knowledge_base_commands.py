"""Knowledge base commands (roadmap step 12; spec 05-spec-gap-check-resume-kb.md section 3). Knowledge bases are
separate from projects; the admin creates them and exposes them to projects. Agents read one by its table of contents
(titles and one-line summaries) and drill down: a page, or the reader's commands on a page's reference id. Search runs
the reader's search over the KB's pages. Pages are written by the admin, or the planner of a project the KB is
exposed to (user: "Planner, admin can too"). Which KBs a worker sees is the planner's call (roadmap step 13): the
project's worker defaults, or the whitelist on the worker's node."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Invalid, Principal
from .command import ReadCommand, WriteCommand
from .permissions import (Authenticated, CanEditArgument, CanEditNode, CanReadKnowledgeBase, CanWriteKnowledgeBase,
                          Permission, RoleIs)
from .request_authorizer import knowledge_base_facts


@dataclass(frozen=True)
class CreateKnowledgeBase(WriteCommand):
    title: str
    summary: str

    def required_permission(self) -> Permission:
        return RoleIs(("admin",))

    def run(self, services, principal: Optional[Principal]) -> Any:
        return services.knowledge_bases.create(self.title, self.summary)


@dataclass(frozen=True)
class ListKnowledgeBases(ReadCommand):
    """The knowledge bases the caller may read, each with the projects it is exposed to."""

    def required_permission(self) -> Permission:
        return Authenticated()

    def run(self, services, principal: Optional[Principal]) -> Any:
        return [kb for kb in services.knowledge_bases.list() if services.policy.can_read_knowledge_base(
            principal, knowledge_base_facts(services, kb.id, principal))]


@dataclass(frozen=True)
class SetKnowledgeBaseExposure(WriteCommand):
    kb_id: int
    project_id: int
    exposed: bool = True

    def required_permission(self) -> Permission:
        return RoleIs(("admin",))

    def run(self, services, principal: Optional[Principal]) -> Any:
        _require_project(services, self.project_id)
        return services.knowledge_bases.set_exposed(self.kb_id, self.project_id, self.exposed)


@dataclass(frozen=True)
class SetKnowledgeBaseWorkerDefault(WriteCommand):
    """The project's planner (or the admin) decides which KBs the project's workers see by default (user: "the
    planner has the responsibility of setting default exposed (to workers) kbs in a project")."""
    kb_id: int
    project_id: int
    on: bool = True

    def required_permission(self) -> Permission:
        return CanEditArgument(self.project_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        _require_project(services, self.project_id)
        return services.knowledge_bases.set_worker_default(self.kb_id, self.project_id, self.on)


@dataclass(frozen=True)
class SetNodeKnowledgeBaseWhitelist(WriteCommand):
    """A node's own whitelist: its workers see only these KBs, defaults or not (user: "a custom white list on a node
    so workers see only the kb's explicitly listed"). Empty removes it (the workers see the project defaults)."""
    node_id: int
    kb_ids: tuple = ()

    def required_permission(self) -> Permission:
        return CanEditNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        services.knowledge_bases.set_node_whitelist(self.node_id, self.kb_ids)
        return node_knowledge_bases(services, self.node_id)


@dataclass(frozen=True)
class GetNodeKnowledgeBaseWhitelist(ReadCommand):
    node_id: int

    def required_permission(self) -> Permission:
        return CanEditNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        return node_knowledge_bases(services, self.node_id)


def node_knowledge_bases(services, node_id: int) -> dict:
    """The node's whitelist (None: it has none) and the KBs a worker on it sees."""
    ancestors = services.tree.ancestors(node_id)
    project_id = ancestors[0].id if ancestors else services.tree.get(node_id).id
    whitelist = [kb.id for kb in services.knowledge_bases.node_whitelist(node_id)]
    return {"node_id": node_id, "whitelist": whitelist or None,
            "worker_sees": [kb.id for kb in services.knowledge_bases.for_worker(project_id, node_id)]}


def _require_project(services, project_id: int) -> None:
    if services.tree.get(project_id).parent_id is not None:
        raise Invalid(f"node {project_id} is not a project: knowledge bases are exposed to projects")


@dataclass(frozen=True)
class GetKnowledgeBaseToc(ReadCommand):
    kb_id: int

    def required_permission(self) -> Permission:
        return CanReadKnowledgeBase(self.kb_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        return services.knowledge_bases.toc(self.kb_id)


@dataclass(frozen=True)
class GetKnowledgeBasePage(ReadCommand):
    kb_id: int
    page_id: int

    def required_permission(self) -> Permission:
        return CanReadKnowledgeBase(self.kb_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        view = services.knowledge_bases.page(self.kb_id, self.page_id)
        return {"page": view.page, "reference_id": view.reference.id, "text": view.text}


@dataclass(frozen=True)
class SearchKnowledgeBase(ReadCommand):
    """The reader's search over the KB's current pages; each hit names the page's reference id and its lines."""
    kb_id: int
    terms: str

    def required_permission(self) -> Permission:
        return CanReadKnowledgeBase(self.kb_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        pages = services.knowledge_bases.toc(self.kb_id)
        ids = services.knowledge_bases.page_reference_ids(self.kb_id)
        found = services.reader.search(principal, self.terms, ids, {}) if ids else {"terms": self.terms,
                                                                                      "results": []}
        return {"kb_id": self.kb_id, "pages": _flat(pages.entries), **found}


@dataclass(frozen=True)
class WriteKnowledgeBasePage(WriteCommand):
    kb_id: int
    title: str
    summary: str
    text: str
    parent_id: Optional[int] = None
    page_id: Optional[int] = None            # a new version of this page

    def required_permission(self) -> Permission:
        return CanWriteKnowledgeBase(self.kb_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        return services.knowledge_bases.write_page(self.kb_id, self.title, self.summary, self.text, self.parent_id,
                                                   self.page_id)


def _flat(entries) -> list[dict]:
    """page id -> title, summary and reference id, so a search hit's reference id names its page."""
    found = []
    for entry in entries:
        found.append({"page_id": entry.page.id, "title": entry.page.title, "summary": entry.page.summary,
                      "reference_id": entry.page.reference_id})
        found += _flat(entry.children)
    return found
