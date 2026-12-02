"""Test support: an in-memory KnowledgeBaseStoragePort."""
from __future__ import annotations

import dataclasses
import itertools

from .ports import KnowledgeBaseStoragePort
from .types import KnowledgeBase, Page


class InMemoryKnowledgeBaseStore(KnowledgeBaseStoragePort):
    def __init__(self):
        self._kbs: dict[int, KnowledgeBase] = {}
        self._pages: dict[int, Page] = {}
        self._kb_ids, self._page_ids = itertools.count(1), itertools.count(1)

    def add_knowledge_base(self, title, summary, created_at):
        kb = KnowledgeBase(next(self._kb_ids), title, summary)
        self._kbs[kb.id] = kb
        return kb

    def get_knowledge_base(self, kb_id):
        return self._kbs.get(kb_id)

    def all_knowledge_bases(self):
        return [self._kbs[k] for k in sorted(self._kbs)]

    def set_exposed(self, kb_id, project_id, exposed):
        kb = self._kbs[kb_id]
        projects = kb.exposed_project_ids | {project_id} if exposed else kb.exposed_project_ids - {project_id}
        self._kbs[kb_id] = dataclasses.replace(kb, exposed_project_ids=frozenset(projects))

    def set_worker_default(self, kb_id, project_id, on):
        kb = self._kbs[kb_id]
        ids = kb.worker_default_project_ids
        self._kbs[kb_id] = dataclasses.replace(
            kb, worker_default_project_ids=frozenset(ids | {project_id} if on else ids - {project_id}))

    def set_node_whitelist(self, node_id, kb_ids):
        for kb_id, kb in list(self._kbs.items()):
            nodes = kb.whitelist_node_ids - {node_id} | ({node_id} if kb_id in kb_ids else set())
            self._kbs[kb_id] = dataclasses.replace(kb, whitelist_node_ids=frozenset(nodes))

    def add_page(self, kb_id, parent_id, title, summary, reference_id, updated_at):
        page = Page(next(self._page_ids), kb_id, parent_id, title, summary, reference_id, updated_at)
        self._pages[page.id] = page
        return page

    def save_page(self, page):
        self._pages[page.id] = page

    def get_page(self, page_id):
        return self._pages.get(page_id)

    def pages(self, kb_id):
        return [self._pages[p] for p in sorted(self._pages) if self._pages[p].kb_id == kb_id]
