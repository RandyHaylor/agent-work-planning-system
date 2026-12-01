"""Knowledge base commands (roadmap step 12; spec 05-spec-gap-check-resume-kb.md section 3). Knowledge bases are
separate from projects; the admin creates them and exposes them to projects. Agents read one by its table of contents
(titles and one-line summaries) and drill down: a page, or the reader's commands on a page's reference id. Search runs
the reader's search over the KB's pages. Pages are written by the admin, or the planner of a project the KB is
exposed to (user: "Planner, admin can too")."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Invalid, Principal
from planning_system.server.domain.access import KnowledgeBaseFacts

from .command import ReadCommand, WriteCommand
from .permissions import Authenticated, CanReadKnowledgeBase, CanWriteKnowledgeBase, Permission, RoleIs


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
            principal, KnowledgeBaseFacts(kb.id, frozenset(kb.exposed_project_ids)))]


@dataclass(frozen=True)
class SetKnowledgeBaseExposure(WriteCommand):
    kb_id: int
    project_id: int
    exposed: bool = True

    def required_permission(self) -> Permission:
        return RoleIs(("admin",))

    def run(self, services, principal: Optional[Principal]) -> Any:
        project = services.tree.get(self.project_id)
        if project.parent_id is not None:
            raise Invalid(f"node {self.project_id} is not a project: knowledge bases are exposed to projects")
        return services.knowledge_bases.set_exposed(self.kb_id, self.project_id, self.exposed)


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
