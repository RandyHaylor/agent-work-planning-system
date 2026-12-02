"""brief_facts (private): reads what a brief may show from the tree and the reference library.

Same reach as context assembly (build log #26/#34): ancestors give only their summaries; only the node's own
content is read. The planner brief also lists the user quotes cited anywhere in the project."""
from __future__ import annotations

from typing import Sequence

from assurance_case import reference_from_dict
from planning_system.errors import DomainError
from planning_system.server.domain.case_quotes import citation_of
from planning_system.server.domain.project_tree import ABANDONED, CONTENT_OPEN
from planning_system.server.domain.references import (ORIGIN_PROPOSAL_RESPONSE, ORIGIN_USER_EXCHANGE, citations_in,
                                                      format_citation)

from .types import BriefFacts, ContentLine, KnowledgeBaseLine, NodeLine, Quote

USER_ORIGINS = frozenset({ORIGIN_USER_EXCHANGE, ORIGIN_PROPOSAL_RESPONSE})


class BriefFactsReader:
    def __init__(self, tree, references, reviews, knowledge_bases=None):
        self._tree = tree
        self._references = references
        self._reviews = reviews
        self._knowledge_bases = knowledge_bases

    def read(self, node_id: int, level_names: Sequence[str], with_user_quotes: bool,
             with_review_history: bool = False, for_worker: bool = False) -> BriefFacts:
        node = self._tree.get(node_id)
        all_ancestors = self._tree.ancestors(node_id)
        ancestors = [a for a in all_ancestors if a.state != ABANDONED]
        project = all_ancestors[0] if all_ancestors else node
        user_quotes = self._user_quotes(project.id) if with_user_quotes else ()
        history = tuple(self._reviews.node_histories(node_id)) if with_review_history else ()
        knowledge_bases = self._knowledge_base_lines(project.id, node_id, for_worker)
        return BriefFacts(_line(node), _line(project), tuple(_line(a) for a in ancestors),
                          tuple(self._content_line(c) for c in self._tree.content(node_id)),
                          user_quotes, tuple(level_names), history, knowledge_bases)

    def _knowledge_base_lines(self, project_id: int, node_id: int, for_worker: bool) -> tuple:
        """A worker's brief: the KBs that worker sees (its node's whitelist, else the project's worker defaults); a
        planner's: the KBs exposed to or defaulted in the project or whitelisted on the node, each marked."""
        if self._knowledge_bases is None:
            return ()
        if for_worker:
            return tuple(KnowledgeBaseLine(kb.id, kb.title, kb.summary)
                         for kb in self._knowledge_bases.for_worker(project_id, node_id))
        return tuple(KnowledgeBaseLine(kb.id, kb.title, kb.summary, tuple(
            mark for mark, on in (("worker default", project_id in kb.worker_default_project_ids),
                                  ("whitelisted on this node", node_id in kb.whitelist_node_ids)) if on))
            for kb in self._knowledge_bases.for_planner(project_id, node_id))

    def _content_line(self, content) -> ContentLine:
        text = self._references.get(content.reference_id).text
        quotes = tuple(q for q in (self._quote(c) for c in self._citations(content, text)) if q is not None)
        element = content.element
        return ContentLine(tuple(sorted(content.tags)), text, quotes,
                           f"{element.element_id} {element.gsn_type}" if element else "")

    @staticmethod
    def _citations(content, text: str) -> list:
        """A GSN element's quotes are its references; a proposal's are inline in its text."""
        if content.element is None:
            return citations_in(text)
        return [citation_of(reference_from_dict(r)) for r in content.element.references]

    def _quote(self, citation):
        try:
            return Quote(format_citation(citation), self._references.render(citation))
        except DomainError:                      # a missing/unreadable reference never breaks the brief
            return None

    def _user_quotes(self, project_id: int) -> tuple:
        seen, quotes = set(), []
        for citation in self._project_citations(project_id):
            key = format_citation(citation)
            if key in seen or not self._is_user_quote(citation.reference_id):
                continue
            seen.add(key)
            quote = self._quote(citation)
            if quote is not None:
                quotes.append(quote)
        return tuple(quotes)

    def _project_citations(self, project_id: int) -> list:
        found = []
        for node in self._tree.list_nodes(project_id):
            for content in self._tree.content(node.id):
                if content.status == CONTENT_OPEN:
                    text = self._references.get(content.reference_id, follow_superseded=False).text
                    found += self._citations(content, text)
        return found

    def _is_user_quote(self, reference_id: str) -> bool:
        try:
            return self._references.get(reference_id, follow_superseded=False).origin in USER_ORIGINS
        except DomainError:
            return False


def _line(node) -> NodeLine:
    return NodeLine(node.id, node.title, node.level_label, node.context_summary, node.branch, node.goal_statement)
