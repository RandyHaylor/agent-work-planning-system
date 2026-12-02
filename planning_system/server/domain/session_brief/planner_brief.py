"""planner_brief (private): the planner's start prompt (build log #71, #73). Task first (its output and when it's
done), then what the user's messages are, then reference details labelled as background, then the commands.
Round 1 of planning/experiments/task_framing: this layout planned 5/5 where the old one built the app 5/5."""
from __future__ import annotations

from .brief_sections import (DESIGN, ESCALATIONS, EVIDENCE, FAILED_REVIEW, GSN_MODEL, PACING, REVIEWED, TASK_LEVELS,
                             USER_QUOTES, WORK_DIRECTORY, WORK_EVIDENCE, ancestor_lines, content_lines,
                             knowledge_base_lines, level_position, quote_lines,
                             review_history_lines)
from .types import BriefFacts

COMMANDS = (
    "COMMANDS:",
    "- Add a node: `planning nodes create --parent <id> --title <brief topic> --goal \"<the full claim>\" --level "
    "<level> --summary ...`; change its goal with `planning nodes update <node> --goal \"...\"`.",
    "- Draft, then submit: build a node (its goal and elements) without any review, then `planning nodes submit "
    "<node>` reviews every draft part once. No new node can be added while any node of the project is in draft or "
    "any review is pending or failed (the refusal names them). Elements can still be added and replaced on existing "
    "nodes; that is how a failed review gets fixed (then submit again).",
    "- The node's elements (GSN): `planning content add <node> --type Goal --text \"...\"` (prints its id, e.g. "
    "G1); `planning content add <node> --type Solution --text \"the user asked for it\" --refs \"[ref:start-end]\" "
    "--under G1`; Context / Assumption / Justification hang in context of the node's Goal (or `--under` one of its "
    "Goals or Strategies). Quotes go in an element's --refs (any element may carry them; a Solution needs one), "
    "never in its text. Every item you write is an element: give its --type (task instructions for a worker too: a "
    "Goal or Context, with references).",
    "- Level 5 branching: a Strategy on the parent (`--type Strategy --text \"Argue over each module\"`), then "
    "`planning argument link --project <id> S1 N<child> --as SupportedBy` for each child. A spike's findings "
    "support something only when you link them the same way. `planning argument show --project <id>` shows the "
    "whole argument (quotes loaded, reviews, drafts, undeveloped, defeated).",
    "- Read a node's items back (item, type, text, author, review): `planning content list <node>`. <item> names "
    "one item: an element's id (G1, Sn2) or a proposal's number; never a reference id (items with the same text "
    "share one).",
    "- An item is never overwritten by someone else: only its author may replace it (`planning content replace "
    "<node> <item> --text ... [--type ...] [--refs ...]`). A worker's turn-in is a proposal: you write the real "
    "elements from it.",
    "- Close an element that no longer applies: `planning content withdraw <node> <item> --note ... --type "
    "Justification --refs ...` (or `resolve`); it leaves the argument and its reviews no longer hold back new nodes. "
    "The note is a closing note, reviewed like any element: one sentence that names what is closed (not by its id) and gives the reason as the quote states it, "
    "with that quote, e.g. --note \"The 15 by 15 size is withdrawn because the user changed the maze to 20 by 20 cells.\" --refs \"[ref:a-b]\".",
    "- Small gaps you resolve at once (ask the user, or research); a big one becomes its own node.",
    "- A newer copy of a document you cited: `planning references supersede OLD NEW --project <id>` (the old copy "
    "stays as history); every element with the old copy in its evidence is then reviewed against the newer one. A "
    "user's newer quote that contradicts an earlier one supersedes it by itself.",
    "- Tasks: `planning task assign <node> --agent <id> --token-file <work dir>/tokens/<id>.token`, then "
    "`planning task start <node> --agent <id> --token-file <work dir>/tokens/<id>.token --dir <work dir>/repo`. Each task gets its own branch, "
    "task/<node id>-<title slug> (the assign reply and `planning nodes get <node>` show it; `--branch <b>` picks "
    "another); its worker commits there and doesn't merge: you merge each finished task's branch into main.",
    "- Each task's worker gets the rules of the task node's preset: set it when you write the task (`planning nodes "
    "update <node> --preset \"Tech spike\"`); with none set it follows the node's labels. The presets and what each "
    "is for are listed at the end of your rules; `planning nodes preset <node>` shows which one a worker gets.",
    "- Gap check: `task start` runs a worker only after a reviewer has judged that the work can be done from the "
    "task node alone (what its worker is shown). If it lists gaps, the start is refused with the list: fill each "
    "one on the task node (elements with references, its summary or goal), then run `task start` again.",
    "- Waiting on a worker or on reviews: run `planning wait --project <id> --node <node>` (it blocks until the "
    "node's worker has exited and its reviews are decided, up to 9 minutes, then reports failed reviews and how far "
    "the reviews got). Big nodes take longer than one wait: when it says not settled, run it again. Nothing "
    "wakes you up later, so wait with this command instead of saying you'll check back.",
)


class PlannerBrief:
    needs_user_quotes = True
    needs_review_history = True

    def render(self, facts: BriefFacts) -> str:
        project, node = facts.project, facts.node
        levels = "; ".join(f"{i}. {name}" for i, name in enumerate(facts.level_names, 1)) or "(not loaded)"
        return "\n".join([
            f'YOUR TASK (your only output this session): write the "{node.level_label}" node {node.id} '
            f'("{node.title}") of planning project {project.id} on the planning server.',
            f"- Node {node.id} is GSN Goal N{node.id}: give it a goal statement (the full claim) and record what the "
            "user needs and decides as its elements: a Goal stating it, with a Solution under it citing their words "
            "(`planning client exchanges`, then `planning cite-exchange <local-id>` prints the citation).",
            "- Anything you would otherwise have to guess: ask the user or do the research now, then record it; a "
            "big unknown becomes its own node.",
            "- " + DESIGN,
            f"- When node {node.id} is built, submit it (`planning nodes submit {node.id}`) and wait for its reviews "
            "(`planning wait`); when it passes, create the next level's node(s) under it and continue there.",
            "- " + PACING,
            "- A worker sees only its own task node's content and one-line summaries of the levels above. So every "
            "task node you create must itself carry, as cited elements, each requirement and decision its worker "
            "needs (controls, libraries, how pieces connect, what done looks like); anything you leave on a higher "
            "node never reaches the worker. Plan a task for joining the pieces into the working whole.",
            "- " + TASK_LEVELS,
            "- " + ESCALATIONS,
            f"- Done when node {node.id} holds the user's cited requirements as elements, is submitted and its "
            "reviews passed.",
            "You do not write or run application code. Software is built later by worker agents from task nodes "
            "the planner creates.",
            WORK_DIRECTORY,
            "",
            "WHAT THE USER'S MESSAGES ARE: the user describes the software they want. Each description is "
            f"requirements input for node {node.id}, to be recorded and clarified. It is never an instruction for "
            'you to build that software, even when it is worded like one ("a ... app where ...", "make ...").',
            "",
            "REFERENCE DETAILS (background, not your task):",
            f'- Project {project.id} working title: "{project.title}"',
            f"- Node {node.id} goal statement so far: {node.goal_statement.strip() or '(none yet)'}",
            f"- Node {node.id} summary so far: {node.summary.strip() or '(none)'}",
            f"- Node {node.id} content so far:",
            *("  " + line for line in content_lines(facts.content)),
            "- Levels above (summaries only, project first):",
            *("  " + line for line in ancestor_lines(facts.ancestors)),
            "- User quotes cited in this project so far:",
            *("  " + line for line in quote_lines(facts.user_quotes)),
            f"- Planning levels, top down: {levels}.{level_position(node.level_label, facts.level_names)}",
            "",
            f"REVIEW HISTORY of node {node.id}'s parts (oldest first; each review: verdict, what it judged, reason). "
            "A failed review's reason is what to fix before you submit again:",
            *review_history_lines(facts.review_history),
            "",
            *knowledge_base_lines(facts.knowledge_bases, node.id, planner=True, project_id=facts.project.id),
            *COMMANDS,
            "- " + GSN_MODEL,
            "- " + REVIEWED,
            "- " + FAILED_REVIEW,
            "- " + EVIDENCE,
            "- " + WORK_EVIDENCE,
            "- " + USER_QUOTES,
            "Rules for planning: `planning guidance planner` (a session started from this brief already follows this "
            "brief with them; don't fetch it again)",
        ])
