"""session_brief: the short start prompt of a task or planner session (build log #71/#72).

Public surface: import from this package, not its files. `fakes` stays a separate test-support submodule.
Private: brief_facts (what a brief may show), brief_sections (shared text), worker_brief / planner_brief
(one layout per role)."""
from .interface import SessionBriefs
from .session_brief_writer import SessionBriefWriter
from .types import BRIEF_ROLES, PLANNER, WORKER, SessionBrief

__all__ = ["BRIEF_ROLES", "PLANNER", "SessionBrief", "SessionBriefWriter", "SessionBriefs", "WORKER"]
