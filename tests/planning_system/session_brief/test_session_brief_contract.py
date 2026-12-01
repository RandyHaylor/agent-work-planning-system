"""Contract tests for session_brief (build log #71/#72): a session's start prompt is ONLY a short brief.
Runs on [fake, real]; the tree is the project_tree fake over the references fake."""
from datetime import datetime, timezone

import pytest

from assurance_case import reference_to_dict
from planning_system.contract import Invalid
from planning_system.server.domain.case_quotes import case_reference
from planning_system.server.domain.case_verification import PartHistory, ReviewHistoryEntry
from planning_system.server.domain.project_tree import ElementFields
from planning_system.server.domain.project_tree.fakes import FakeProjectTree, InMemoryTreeStorage, TickingClock
from planning_system.server.domain.references import parse_citation
from planning_system.server.domain.references.fakes import FakeReferenceLibrary
from planning_system.server.domain.session_brief import PLANNER, WORKER, SessionBriefWriter
from planning_system.server.domain.session_brief.fakes import FakeSessionBriefs

LEVELS = ("What we're doing", "Definition of done", "High-level plan", "Walkthroughs", "Module specs",
          "Test scaffold (per module)", "Build (task nodes per module)")
MAX_LINES = 80
T0 = datetime(2026, 11, 30, tzinfo=timezone.utc)


def review(verdict, statement, reason, superseded=False, refs=("ref-q:1-2",)):
    return ReviewHistoryEntry("rev-1", "element", verdict, superseded, reason, statement, refs, T0, T0)


class Histories:
    """Stands in for case_verification's node_histories: the task node's parts and their reviews."""

    def __init__(self, node_id):
        self._node_id = node_id

    def node_histories(self, node_id):
        if node_id != self._node_id:
            return ()
        return (PartHistory("N4 Goal", ()),
                PartHistory("G1 Goal", (review("failed", "Grid is 12x12", "quote says 10 by 10", superseded=True),
                                        review("passed", "Grid is 10x10", "matches the quote"))))


@pytest.fixture(params=["fake", "real"])
def env(request):
    refs = FakeReferenceLibrary()
    tree = FakeProjectTree(InMemoryTreeStorage(), refs, TickingClock())
    cls = FakeSessionBriefs if request.param == "fake" else SessionBriefWriter
    project = tree.create(None, "Maze game", "what we're doing", "PROJECT-SUMMARY")
    l2 = tree.create(project.id, "Done", "definition of done", "DOD-SUMMARY")
    tree.add_content(l2.id, "ANCESTOR-REQUIREMENT", ("requirement",), "planner-1")
    task = tree.create(l2.id, "Pick the grid size", "definition of done", "TASK-SUMMARY")
    quote = refs.store_user_exchange("s-1", "Make it a 10 by 10 grid.", "How big?", "2026-11-30T17:00:01+00:00")
    cited = reference_to_dict(case_reference(parse_citation(f"[{quote.id}:1-2]")))
    tree.add_content(task.id, "Grid is 10x10", (), "planner-1", ElementFields("G1", "Goal", (cited,)))
    tree.add_content(task.id, "Mazes are for kids", (), "planner-1", ElementFields("C1", "Context"))
    return cls(tree, refs, Histories(task.id)), (project, l2, task), quote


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
    assert "so the planner can confirm it with the user" in text and "your final message must quote that id" in text
    # build log #124: the turn-in is a proposal; only a dispute of an element is a Challenge
    assert "Your turn-in is a proposal" in text
    assert "--challenges <element id>` only when you dispute that element" in text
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
    text = cls(tree, refs, Histories(None)).brief(task.id, WORKER, LEVELS).text
    assert ("Work on branch task/7-grid-size (create it from main if it doesn't exist) and commit there; "
            "don't merge.") in text


def test_2_worker_brief_has_own_content_with_quotes_and_ancestor_summaries_only(env):
    briefs, (project, l2, task), quote = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    assert "TASK-SUMMARY" in text and "[G1 Goal] Grid is 10x10" in text and "[C1 Context] Mazes are for kids" in text
    assert "Make it a 10 by 10 grid." in text                     # the element's reference, rendered inline
    assert text.index("PROJECT-SUMMARY") < text.index("DOD-SUMMARY")
    assert "ANCESTOR-REQUIREMENT" not in text


def test_3_worker_brief_lists_the_evidence_commands(env):
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    for word in ("planning load", "planning cite"):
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
    assert "every task node you create must itself carry, as cited elements" in text
    assert "Plan a task for joining the pieces into the working whole" in text
    assert text.index("YOUR TASK") < text.index("REFERENCE DETAILS (background, not your task)")
    assert all(level in text for level in LEVELS)
    assert quote.id in text                                         # user quotes cited in the project
    assert "planning cite-exchange" in text and "planning guidance planner" in text
    assert "ask the user" in text.lower()
    # build log #86: never overwrite an agent's report; #124: a worker's turn-in is a proposal
    assert "only its author may replace it" in text and "A worker's turn-in is a proposal" in text
    assert "planning content list <node>" in text                     # build log #86 (2)
    assert "planning content withdraw <node> <item> --note" in text
    assert "goal statement so far: (none yet)" in text
    # build log #86 (6): each task has its own branch; workers commit there, the planner merges
    assert "`planning task assign <node> --agent <id> --token-file" in text and "task/<node id>-<title slug>" in text
    assert "you merge each finished task's branch into main" in text


def test_4k_planner_brief_says_the_guidance_is_already_in_the_session(env):
    """Roadmap step 10: "The planner's context reached about 380k tokens." The cold-start planner fetched
    `planning guidance planner` (about 26k characters) although it was already appended to its prompt."""
    briefs, (project, l2, task), quote = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    assert "already follows this brief" in text and "don't fetch it again" in text


def test_4b_planner_brief_states_draft_then_submit_the_gate_and_supersede(env):
    """Build log #124: drafts, then `planning nodes submit`; no new node while a node is in draft or a review is open;
    a newer document copy is marked with `planning references supersede`."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    assert "Draft, then submit" in text and f"planning nodes submit {task.id}" in text
    assert "No new node can be added while any node of the project is in draft or any review is pending or failed" \
        in text
    assert "planning references supersede OLD NEW --project" in text
    assert "the claim and its references don't line up. Neither side is assumed right" in text


def test_4c_worker_brief_says_turn_ins_are_not_claim_reviewed(env):
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    assert "The planner checks every claim against its citations" in text


def test_4d_planner_brief_names_gsn_as_our_model_and_the_element_commands(env):
    """Build log #106, #124: GSN (GSN Community Standard v3, SCSC ACWG, CC BY 4.0) is our model; the node tree is the
    argument; the reviewer judges every sentence and each element's GSN type."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    assert "Our model is GSN, Goal Structuring Notation (GSN Community Standard v3, SCSC Assurance Case Working " \
           "Group, CC BY 4.0, https://scsc.uk/gsn)" in text
    assert "The node tree is one GSN argument" in text and f"Node {task.id} is GSN Goal N{task.id}" in text
    for command in ("planning content add <node> --type Goal", "--under G1", "planning argument link",
                    "planning argument show", "--goal"):
        assert command in text
    assert "does this sentence make a claim not fully supported by an included user or document reference" in text
    assert "right GSN type" in text


def test_4e_planner_brief_says_how_design_decisions_get_backed(env):
    """Build log #141. User 2026-12-01: "Design decisions bottom out in docs or your approval."; the two checks."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    for expected in ("ARGUMENT check", "EVIDENCE check", "do the elements under it, taken together, support it",
                     "A high-level Goal is backed by the Goals and Strategy under it",
                     "a document (`planning load` + `planning cite`", "the user's approval",
                     "propose the design to the user", "`planning cite-exchange <local-id>`"):
        assert expected in text


def test_4f_planner_brief_says_keep_going_and_gather_questions(env):
    """Roadmap step 5 (build log #143). User 2026-12-01: "yes on continue AND if they have questions or approvals,
    they keep going if possible to do what they can that doesn't currently require answers or approvals - stopping
    when they hit a point they need to and gathering all answers/approvals"."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    for expected in ("don't stop for a go-ahead after each level", "keep doing everything you can that doesn't need",
                     "ask all the gathered questions and approvals together"):
        assert expected in text
    assert "go-ahead" not in briefs.brief(task.id, WORKER, LEVELS).text


def test_4g_planner_brief_makes_test_scaffolds_tasks_that_reach_the_repo(env):
    """Roadmap step 9 (build log #148): "Test scaffolds (level 6) never become files. ... The scaffold has to reach
    the repo or the task node as part of the process." Lead: level 6 = tasks whose workers commit hollow modules +
    tests; build tasks depend on them and carry interfaces with data shapes and file paths."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    for expected in ("Level 6 (test scaffold)", "commits the module's hollow code", "and its tests",
                     "Level 7 (build)", "`--depends-on` its level-6 task", "every data shape", "file paths"):
        assert expected in text


def test_4h_planner_brief_handles_worker_escalation_drafts_at_once(env):
    """Roadmap step 9: "A worker's escalation node blocks the project. ... Planner guidance must cover handling
    escalation drafts. Keep "drafts block"" (build log #148)."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    for expected in ("escalation", "draft node with no goal statement", "`planning nodes state <node> abandoned`",
                     "--summary \"Abandoned: <why>\"", "part of your job"):
        assert expected in text


def test_4i_planner_brief_gives_a_work_directory_and_keeps_tokens_in_files(env):
    """Roadmap step 9: "It created the project repo at `/home/aikenyon/maze-game` and the worker token at
    `~/.config/`. The setup or brief should give a work directory for these." (build log #148)."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    for expected in ("WORK DIRECTORY", "<work dir>/repo", "<work dir>/tokens/", "--token-file",
                     "Never print a token"):
        assert expected in text


def test_4j_planner_brief_says_how_a_closing_note_passes_review(env):
    """Roadmap step 9: closing notes are "typed and reviewed" (user: "Keep: typed + reviewed"); gemma failed them every
    time. The brief says what a correct closing note is: one sentence giving the reason, with its quote (#149)."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    for expected in ("closing note, reviewed like any element", "names what is closed (not by its id)",
                     "gives the reason as the quote states it",
                     "The 15 by 15 size is withdrawn because the user changed the maze to 20 by 20 cells.", "--type Justification --refs"):
        assert expected in text


def test_4l_both_briefs_say_how_to_capture_and_cite_evidence_of_our_own_work(env):
    """Roadmap step 11 (build log #153). User: "We use system captured evidence as a requirement but allow quoting agent
    text in a node as an optional inclusion that is encouraged over paraphrasing"; agent text backs "Only 'agent said
    X'"."""
    briefs, (_, _, task), _ = env
    for role in (WORKER, PLANNER):
        text = briefs.brief(task.id, role, LEVELS).text
        for expected in ("`planning evidence run", "-- <command>", "`planning evidence commit", "`planning evidence file",
                         "`planning evidence messages <agent>`", "`planning evidence agent-text <agent> <number>`",
                         "rather than paraphrase", "only that the agent said it",
                         "never typed or pasted",
                         "can't cite text you wrote yourself",                             # build log #154
                         "a Solution names the evidence item and the result is the Goal above it",   # #155
                         "Solution \"Captured run of `node --test maze.test.js` at 56207c2.\""):
            assert expected in text, (role, expected)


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


def test_8_planner_brief_shows_each_parts_review_history_with_failure_reasons(env):
    """Build log #138. User 2026-11-30: "the node brief and `argument show` present it to the planner/admin"."""
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, PLANNER, LEVELS).text
    assert "REVIEW HISTORY" in text
    assert "- N4 Goal: never submitted" in text
    assert '#1 FAILED (superseded) [element] "Grid is 12x12" refs ref-q:1-2: quote says 10 by 10' in text
    assert '#2 passed [element] "Grid is 10x10" refs ref-q:1-2: matches the quote' in text
    assert text.index("#1 FAILED") < text.index("#2 passed") < text.index("COMMANDS:")


def test_9_worker_brief_has_no_review_history(env):
    briefs, (_, _, task), _ = env
    text = briefs.brief(task.id, WORKER, LEVELS).text
    assert "REVIEW HISTORY" not in text and "quote says 10 by 10" not in text
