"""Test support: a recording SessionBriefs. The briefs are pure text over the tree/reference fakes, so the fake
writes them with the real layouts and records each call (node_id, role, level_names) for command tests."""
from .interface import SessionBriefs
from .session_brief_writer import SessionBriefWriter


class FakeSessionBriefs(SessionBriefs):
    def __init__(self, tree, references, reviews, exposed_knowledge_bases=None):
        self._writer = SessionBriefWriter(tree, references, reviews, exposed_knowledge_bases)
        self.calls = []

    def brief(self, node_id, role, level_names=()):
        self.calls.append((node_id, role, tuple(level_names)))
        return self._writer.brief(node_id, role, level_names)
