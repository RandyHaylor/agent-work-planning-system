"""session_brief_writer: role -> brief layout (strategy) over the facts the node may show."""
from __future__ import annotations

from planning_system.errors import Invalid

from .brief_facts import BriefFactsReader
from .interface import SessionBriefs
from .planner_brief import PlannerBrief
from .types import PLANNER, WORKER, SessionBrief
from .worker_brief import WorkerBrief

LAYOUTS = {WORKER: WorkerBrief(), PLANNER: PlannerBrief()}


class SessionBriefWriter(SessionBriefs):
    def __init__(self, tree, references, reviews, knowledge_bases=None):
        """reviews: a ReviewHistoryPort (the planner brief shows each part's review history, build log #138);
        knowledge_bases: the KnowledgeBases (roadmap steps 12-13): a worker brief names the KBs that worker sees
        (`for_worker`), a planner brief the ones `for_planner` gives. A brief names them only; agents read them by
        table of contents."""
        self._facts = BriefFactsReader(tree, references, reviews, knowledge_bases)

    def brief(self, node_id, role, level_names=()):
        layout = LAYOUTS.get(role)
        if layout is None:
            raise Invalid(f"no brief for role '{role}' (expected one of: {', '.join(LAYOUTS)})")
        facts = self._facts.read(node_id, level_names, with_user_quotes=layout.needs_user_quotes,
                                 with_review_history=layout.needs_review_history, for_worker=role == WORKER)
        return SessionBrief(node_id, role, layout.render(facts))
