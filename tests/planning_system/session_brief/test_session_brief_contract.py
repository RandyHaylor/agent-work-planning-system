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
    tree.add_content(l2.id, "ANCESTOR-REQUIREMENT", ("requirement",), "planner-1")
    task = tree.create(l2.id, "Pick the grid size", "definition of done", "TASK-SUMMARY")
    quote = refs.store_user_exchange("s-1", "Make it a 10 by 10 grid.", "How big?")
    tree.add_content(task.id, f"Grid is 10x10 [{quote.id}:1-2]", (), "planner-1")
    tree.add_content(task.id, "ASK USER: walls or no walls?", (), "planner-1")
    return cls(tree, refs), (project, l2, task), quote


def test_1_worker_brief_names_role_task_and_turn_in(env):
    briefs, (project, l2, task), _ = env
    brief = briefs.brief(task.id, WORKER, LEVELS)
    assert (brief.node_id, brief.role) == (task.id, WORKER)
    assert brief.text.startswith("TASK-SUMMARY This is for the in-progress project \"Maze game\".")
    assert f"YOU ONLY DO THIS ONE JOB (pick the grid size, task {task.id}), PER THESE RULES:" in brief.text
    assert f"planning content add {task.id} --text" in brief.text
    # build log #74: the job first; craft vs scope; a turn-in that must return an id; the rest is other people's work
    text = brief.text
    assert text.index("YOU ONLY DO THIS ONE JOB") < text.index("other people's work; for your information only")
    assert "How you do it is your craft and your call" in text and "don't add features" in text
    assert "VERIFY WITH USER:" in text and "your final message must quote that id" in text
    # build log #79: claims about the work cite the loaded test output
    assert "Save the test run's output to a file, `planning load <file> --strategy text_passthrough`" in text
    assert "add `--strategy text_passthrough` so every line is kept" in text      # build log #83
    assert "the claim and its references don't line up. Neither side is assumed right" in text   # #92
    assert "planning guidance worker" in brief.text
    assert "you can't mark it done" in brief.text
    assert f"planning content list {task.id}" in brief.text           # build log #86 (2)
    assert "Work on branch" not in brief.text                          # not assigned: no branch yet


@pytest.mark.parametrize("cls", [FakeSessionBriefs, SessionBriefWriter])
def test_1b_worker_brief_states_the_task_branch(cls):
    """Build log #86 (6): the worker brief names the task's branch."""
    refs = FakeReferenceLibrary()
    tree = FakeProjectTree(InMemoryTreeStorage(), refs, TickingClock())
    project = tree.create(None, "Maze game", "what we're doing", "PROJECT-SUMMARY")
    task = tree.create(project.id, "Grid size", "definition of done", "TASK-SUMMARY")
    tree.update(task.id, branch="task/7-grid-size")
    text = cls(tree, refs).brief(task.id, WORKER, LEVELS).text
    assert ("Work on branch task/7-grid-size (create it from main if it doesn't exist) and commit there; "
            "don't merge.") in text


def test_2_worker_brief_has_own_content_with_quotes_and_ancestor_summaries_only(env):
    briefs, (project, l2, task), quote = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    assert "TASK-SUMMARY" in text and "Grid is 10x10" in text and "ASK USER: walls" in text
    assert "Make it a 10 by 10 grid." in text                     # the cited quote, rendered inline
    assert text.index("PROJECT-SUMMARY") < text.index("DOD-SUMMARY")
    assert "ANCESTOR-REQUIREMENT" not in text


def test_3_worker_brief_lists_the_evidence_commands(env):
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    for word in ("VERIFY WITH USER:", "planning load", "planning cite"):
        assert word in text


def test_4_planner_brief_has_project_node_levels_quotes_and_rules_pointer(env):
    briefs, (project, l2, task), quote = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    assert text.startswith(f"YOUR TASK (your only output this session): write the ")
    assert f'node {task.id} ("Pick the grid size") of planning project {project.id}' in text
    assert f'Project {project.id} working title: "Maze game"' in text
    # build log #73: no building; user messages are requirements input; context is background
    assert "You do not write or run application code" in text
    assert "never an instruction for you to build" in text
    # build log #82: requirements reach a worker only through its task node's own content
    assert "every task node you create must itself carry, as cited content" in text
    assert "Plan a task for joining the pieces into the working whole" in text
    assert text.index("YOUR TASK") < text.index("REFERENCE DETAILS (background, not your task)")
    assert all(level in text for level in LEVELS)
    assert quote.id in text                                         # user quotes cited in the project
    assert "planning cite-exchange" in text and "planning guidance planner" in text
    assert "ask the user" in text.lower()
    # build log #86: never overwrite an agent's report; add your own note
    assert "only its author may replace it" in text and "add your own note" in text
    assert "planning content list <node>" in text                     # build log #86 (2)
    assert "planning content resolve <node> <item> --note" in text and "planning content withdraw" in text
    # build log #86 (6): each task has its own branch; workers commit there, the planner merges
    assert "`planning task assign <node> --agent <id>`" in text and "task/<node id>-<title slug>" in text
    assert "you merge each finished task's branch into main" in text


def test_4b_planner_brief_states_the_review_gate_and_supersede(env):
    """Reviews on write; no new node until earlier items pass; a newer document copy is marked with
    `planning references supersede`."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    assert "Every item you write is reviewed as soon as it is written" in text
    assert "no new node can be added until every earlier planning item in the project has passed review" in text
    assert "planning references supersede OLD NEW --project" in text
    assert "the claim and its references don't line up. Neither side is assumed right" in text


def test_4c_worker_brief_says_turn_ins_are_not_claim_reviewed(env):
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    assert "The planner checks every claim against its citations" in text


def test_4d_planner_brief_names_gsn_as_our_model_and_the_case_commands(env):
    """Build log #106: GSN (GSN Community Standard v3, SCSC ACWG, CC BY 4.0) is our model; the node's argument goes in
    its assurance case; the reviewer judges every sentence and each element's GSN type."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    assert "Our model is GSN, Goal Structuring Notation (GSN Community Standard v3, SCSC Assurance Case Working " \
           "Group, CC BY 4.0, https://scsc.uk/gsn)" in text
    for command in ("planning case add <node> --type Goal", "--supports G1", "planning case link", "planning case show"):
        assert command in text
    assert "does this sentence make a claim not fully supported by an included user or document reference" in text
    assert "right GSN type" in text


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
    assert f'node {project.id} ("Maze game") of planning project {project.id}' in text
    assert "(none: this is the project)" in text
