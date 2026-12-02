"""KnowledgeBaseService: the real KnowledgeBases over its storage port and the reference library. A page's stored text
is "# <title>", its summary and its body, so the reader's table of contents and search see all three."""
from __future__ import annotations

import dataclasses

from planning_system.errors import Invalid, NotFound

from .interface import KnowledgeBases
from .ports import KnowledgeBaseStoragePort
from .types import PageView, Toc, TocEntry


def page_text(title: str, summary: str, body: str) -> str:
    return f"# {title}\n\n{summary}\n\n{body.strip()}\n"


class KnowledgeBaseService(KnowledgeBases):
    def __init__(self, storage: KnowledgeBaseStoragePort, references, clock):
        self._storage, self._references, self._clock = storage, references, clock

    def create(self, title, summary):
        _require_line("title", title)
        _require_line("summary", summary)
        return self._storage.add_knowledge_base(title.strip(), summary.strip(), self._clock.now())

    def get(self, kb_id):
        kb = self._storage.get_knowledge_base(kb_id)
        if kb is None:
            raise NotFound(f"knowledge base {kb_id}")
        return kb

    def list(self):
        return self._storage.all_knowledge_bases()

    def set_exposed(self, kb_id, project_id, exposed):
        self.get(kb_id)
        self._storage.set_exposed(kb_id, project_id, exposed)
        return self.get(kb_id)

    def exposed_to(self, project_id):
        return [kb for kb in self.list() if project_id in kb.exposed_project_ids]

    def set_worker_default(self, kb_id, project_id, on):
        self.get(kb_id)
        self._storage.set_worker_default(kb_id, project_id, on)
        return self.get(kb_id)

    def set_node_whitelist(self, node_id, kb_ids):
        ids = sorted({self.get(int(kb_id)).id for kb_id in kb_ids})
        self._storage.set_node_whitelist(node_id, ids)
        return self.node_whitelist(node_id)

    def node_whitelist(self, node_id):
        return [kb for kb in self.list() if node_id in kb.whitelist_node_ids]

    def for_worker(self, project_id, node_id):
        return self.node_whitelist(node_id) or [kb for kb in self.list()
                                                if project_id in kb.worker_default_project_ids]

    def for_planner(self, project_id, node_id):
        return [kb for kb in self.list() if project_id in kb.exposed_project_ids
                or project_id in kb.worker_default_project_ids or node_id in kb.whitelist_node_ids]

    def toc(self, kb_id):
        kb = self.get(kb_id)
        pages = self._storage.pages(kb_id)

        def entries(parent_id):
            return tuple(TocEntry(p, entries(p.id)) for p in pages if p.parent_id == parent_id)
        return Toc(kb, entries(None))

    def page(self, kb_id, page_id):
        page = self._own_page(kb_id, page_id)
        reference = self._references.get(page.reference_id)
        return PageView(page, reference.text, reference)

    def write_page(self, kb_id, title, summary, body, parent_id=None, page_id=None):
        self.get(kb_id)
        _require_line("title", title)
        _require_line("summary", summary)
        if parent_id is not None:
            self._own_page(kb_id, parent_id)
        text = page_text(title.strip(), summary.strip(), body)
        if page_id is None:
            reference = self._references.store_knowledge_base_text(text, kb_id)
            return self._storage.add_page(kb_id, parent_id, title.strip(), summary.strip(), reference.id,
                                          self._clock.now())
        page = self._own_page(kb_id, page_id)
        reference = self._references.store_knowledge_base_text(text, kb_id, replaces=page.reference_id)
        updated = dataclasses.replace(page, title=title.strip(), summary=summary.strip(), reference_id=reference.id,
                                      parent_id=page.parent_id if parent_id is None else parent_id,
                                      updated_at=self._clock.now())
        self._storage.save_page(updated)
        return updated

    def page_reference_ids(self, kb_id):
        self.get(kb_id)
        return [p.reference_id for p in self._storage.pages(kb_id)]

    def _own_page(self, kb_id, page_id):
        page = self._storage.get_page(page_id)
        if page is None or page.kb_id != kb_id:
            raise NotFound(f"page {page_id} of knowledge base {kb_id}")
        return page


def _require_line(name: str, value: str) -> None:
    if not value or not value.strip():
        raise Invalid(f"a knowledge base {name} is required")
    if "\n" in value.strip():
        raise Invalid(f"a knowledge base {name} is one line (the table of contents shows it)")
