"""brief_facts (private): reads what a brief may show from the tree and the reference library.

Same reach as context assembly (build log #26/#34): ancestors give only their summaries; only the node's own
content is read. The planner brief also lists the user quotes cited anywhere in the project."""
from __future__ import annotations

from typing import Sequence

from planning_system.errors import DomainError
from planning_system.server.domain.project_tree import ABANDONED
from planning_system.server.domain.references import (ORIGIN_PROPOSAL_RESPONSE, ORIGIN_USER_EXCHANGE, citations_in,
                                                      format_citation)

from .types import BriefFacts, ContentLine, NodeLine, Quote

USER_ORIGINS = frozenset({ORIGIN_USER_EXCHANGE, ORIGIN_PROPOSAL_RESPONSE})


class BriefFactsReader:
    def __init__(self, tree, references):
        self._tree = tree
        self._references = references

    def read(self, node_id: int, level_names: Sequence[str], with_user_quotes: bool) -> BriefFacts:
        node = self._tree.get(node_id)
        all_ancestors = self._tree.ancestors(node_id)
        ancestors = [a for a in all_ancestors if a.state != ABANDONED]
        project = all_ancestors[0] if all_ancestors else node
        user_quotes = self._user_quotes(project.id) if with_user_quotes else ()
        return BriefFacts(_line(node), _line(project), tuple(_line(a) for a in ancestors),
                          tuple(self._content_line(c) for c in self._tree.content(node_id)),
                          user_quotes, tuple(level_names))

    def _content_line(self, content) -> ContentLine:
        text = self._references.get(content.reference_id).text
        quotes = tuple(q for q in (self._quote(c) for c in citations_in(text)) if q is not None)
        return ContentLine(tuple(sorted(content.tags)), text, quotes)

    def _quote(self, citation):
        try:
            return Quote(format_citation(citation), self._references.render(citation))
        except DomainError:                      # a missing/unreadable reference never breaks the brief
            return None

    def _user_quotes(self, project_id: int) -> tuple:
        seen, quotes = set(), []
        for found in self._tree.project_citations(project_id):
            citation = found.citation
            key = format_citation(citation)
            if key in seen or not self._is_user_quote(citation.reference_id):
                continue
            seen.add(key)
            quote = self._quote(citation)
            if quote is not None:
                quotes.append(quote)
        return tuple(quotes)

    def _is_user_quote(self, reference_id: str) -> bool:
        try:
            return self._references.get(reference_id, follow_superseded=False).origin in USER_ORIGINS
        except DomainError:
            return False


def _line(node) -> NodeLine:
    return NodeLine(node.id, node.title, node.level_label, node.context_summary, node.branch)
