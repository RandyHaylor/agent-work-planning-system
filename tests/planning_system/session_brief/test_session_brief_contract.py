"""Contract tests for session_brief (build log #71/#72): a session's start prompt is ONLY a short brief.
Runs on [fake, real]; the tree is the project_tree fake over the references fake."""
import pytest

from planning_system.contract import Invalid
from planning_system.server.domain.project_tree.fakes import FakeProjectTree, InMemoryTreeStorage, TickingClock
from planning_system.server.domain.references.fakes import FakeReferenceLibrary
from planning_system.server.domain.session_brief import PLANNER, WORKER, SessionBriefWriter
from planning_system.server.domain.session_brief.fakes import FakeSessionBriefs

LEVELS = ("What we're doing", "Definition of done", "High-level plan", "Walkthroughs", "Module specs",
          "Test scaffold (per module)", "Build (task nodes per module)")
MAX_LINES = 80


@pytest.fixture(params=["fake", "real"])
def env(request):
    refs = FakeReferenceLibrary()
    tree = FakeProjectTree(InMemoryTreeStorage(), refs, TickingClock())
    cls = FakeSessionBriefs if request.param == "fake" else SessionBriefWriter
    project = tree.create(None, "Maze game", "what we're doing", "PROJECT-SUMMARY")
    l2 = tree.create(project.id, "Done", "definition of done", "DOD-SUMMARY")
    tree.add_content(l2.id, "ANCESTOR-REQUIREMENT", ("requirement",))
    task = tree.create(l2.id, "Pick the grid size", "definition of done", "TASK-SUMMARY")
    quote = refs.store_user_exchange("s-1", "Make it a 10 by 10 grid.", "How big?")
    tree.add_content(task.id, f"Grid is 10x10 [{quote.id}:1-2]", ("requirement",))
    tree.add_content(task.id, "ASK USER: walls or no walls?", ("open_items",))
    return cls(tree, refs), (project, l2, task), quote


def test_1_worker_brief_names_role_task_and_turn_in(env):
    briefs, (project, l2, task), _ = env
    brief = briefs.brief(task.id, WORKER, LEVELS)
    assert (brief.node_id, brief.role) == (task.id, WORKER)
    assert f'WORKER for task {task.id}, "Pick the grid size"' in brief.text
    assert f"planning content add {task.id} --tags" in brief.text
    assert "planning guidance worker" in brief.text
    assert "can't mark the task done" in brief.text


def test_2_worker_brief_has_own_content_with_quotes_and_ancestor_summaries_only(env):
    briefs, (project, l2, task), quote = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    assert "TASK-SUMMARY" in text and "Grid is 10x10" in text and "ASK USER: walls" in text
    assert "Make it a 10 by 10 grid." in text                     # the cited quote, rendered inline
    assert text.index("PROJECT-SUMMARY") < text.index("DOD-SUMMARY")
    assert "ANCESTOR-REQUIREMENT" not in text


def test_3_worker_brief_lists_claim_tags_and_evidence_commands(env):
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    for word in ("requirement", "decision", "plan", "technical", "documentation", "note", "open_items",
                 "RESEARCH:", "ASK USER:", "VERIFY WITH USER:", "planning load", "planning cite"):
        assert word in text


def test_4_planner_brief_has_project_node_levels_quotes_and_rules_pointer(env):
    briefs, (project, l2, task), quote = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    assert f'PLANNER for project {project.id}, "Maze game"' in text
    assert f'{task.id} "Pick the grid size"' in text
    assert all(level in text for level in LEVELS)
    assert quote.id in text                                         # user quotes cited in the project
    assert "planning cite-exchange" in text and "planning guidance planner" in text
    assert "ask the user" in text.lower()


def test_5_briefs_are_short_and_not_json(env):
    briefs, (_, _, task), _ = env
    for role in (WORKER, PLANNER):
        text = briefs.brief(task.id, role, LEVELS).text
        assert len(text.splitlines()) < MAX_LINES
        assert not text.lstrip().startswith("{") and '"context_summary"' not in text


def test_6_unknown_role_is_invalid(env):
    briefs, (_, _, task), _ = env
    with pytest.raises(Invalid):
        briefs.brief(task.id, "admin", LEVELS)


def test_7_brief_on_a_project_node(env):
    briefs, (project, _, _), _ = env
    text = briefs.brief(project.id, PLANNER, LEVELS).text
    assert f'PLANNER for project {project.id}, "Maze game"' in text
