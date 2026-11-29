"""planner_brief (private): the planner's start prompt (build log #71, #73). Task first (its output and when it's
done), then what the user's messages are, then reference details labelled as background, then the commands.
Round 1 of planning/experiments/task_framing: this layout planned 5/5 where the old one built the app 5/5."""
from __future__ import annotations

from .brief_sections import (EVIDENCE, FAILED_REVIEW, GSN_MODEL, REVIEWED, USER_QUOTES, ancestor_lines, content_lines,
                             level_position, quote_lines)
from .types import BriefFacts

COMMANDS = (
    "COMMANDS:",
    "- Add a node: `planning nodes create --parent <id> --title ... --level <level> --summary ...`",
    "- Every item you write is reviewed as soon as it is written; no new node can be added until every earlier "
    "planning item in the project has passed review (the refusal names the open reviews). Content can still be "
    "added to existing nodes; that is how a failed review gets fixed.",
    "- The node's argument (GSN): `planning case add <node> --type Goal --statement \"...\"` (prints its id, e.g. "
    "G1); `planning case add <node> --type Solution --statement \"the user asked for it\" --refs "
    "\"[ref:start-end]\" --supports G1`; `--in-context-of G1` for Context / Assumption / Justification. Quotes go "
    "in an element's --refs (any element may carry them; a Solution needs one), never in its statement. "
    "`planning case link <node> SOURCE TARGET --as SupportedBy|InContextOf|Challenges`; `planning case update <node> "
    "ID [--statement ...] [--refs ...] [--undeveloped true/false]`; `planning case remove <node> ID`; "
    "`planning case show <node>` (every element with its quotes loaded and its review).",
    "- Add content (task instructions for a worker, notes, open questions): `planning content add <node> --text "
    "\"... [ref:start-end]\"`",
    "- Read a node's items back (id, text, author, latest review): `planning content list <node>`",
    "- A content item (e.g. a worker's report) is never overwritten: only its author may replace it "
    "(`planning content replace`); to comment or correct, add your own note item.",
    "- Close an item (e.g. an answered ASK USER, or a report that no longer applies): "
    "`planning content resolve <node> <item> --note \"... [ref:start-end]\"` (cite the user's "
    "answer) or `planning content withdraw <node> <item> --note ...`. Closed items leave the open-items list, and "
    "their reviews no longer hold back new nodes.",
    "- Open items: `planning content add <node> --text \"ASK USER: ...\"` (one per line: ASK USER:, RESEARCH: or VERIFY WITH USER:); "
    "list them: `planning open-items --project <id>`",
    "- A newer copy of a document you cited: `planning references supersede OLD NEW --project <id>` (the old copy "
    "stays as history); every item citing the old copy is then reviewed against the newer one. A user's newer "
    "quote that contradicts an earlier one supersedes it by itself.",
    "- Tasks: `planning task assign <node> --agent <id>`, then "
    "`planning task start <node> --agent <id> --token <worker token> --dir <dir>`. Each task gets its own branch, "
    "task/<node id>-<title slug> (the assign reply and `planning nodes get <node>` show it; `--branch <b>` picks "
    "another); its worker commits there and doesn't merge: you merge each finished task's branch into main.",
    "- Waiting on a worker or on reviews: run `planning wait --project <id> --node <node>` (it blocks until the "
    "node's worker has exited and its reviews are decided, up to 9 minutes, then reports failed reviews). Nothing "
    "wakes you up later, so wait with this command instead of saying you'll check back.",
)


class PlannerBrief:
    needs_user_quotes = True

    def render(self, facts: BriefFacts) -> str:
        project, node = facts.project, facts.node
        levels = "; ".join(f"{i}. {name}" for i, name in enumerate(facts.level_names, 1)) or "(not loaded)"
        return "\n".join([
            f'YOUR TASK (your only output this session): write the "{node.level_label}" node {node.id} '
            f'("{node.title}") of planning project {project.id} on the planning server.',
            f"- Record what the user needs and decides in node {node.id}'s assurance case (GSN): a Goal stating it, "
            "SupportedBy a Solution citing their words (`planning client exchanges`, then `planning cite-exchange "
            "<local-id>` prints the citation).",
            f"- Anything you would otherwise have to guess goes in as an open item on node {node.id} "
            "(`ASK USER: ...` or `RESEARCH: ...`), then you ask the user those questions or do that research.",
            "- When this level is settled, create the next level's node(s) under it and continue there.",
            "- A worker sees only its own task node's content and one-line summaries of the levels above. So every "
            "task node you create must itself carry, as cited content, each requirement and decision its worker "
            "needs (controls, libraries, how pieces connect, what done looks like); anything you leave on a higher "
            "node never reaches the worker. Plan a task for joining the pieces into the working whole.",
            f"- Done when node {node.id}'s case holds the user's cited requirements and your open items are answered "
            "or listed.",
            "You do not write or run application code. Software is built later by worker agents from task nodes "
            "the planner creates.",
            "",
            "WHAT THE USER'S MESSAGES ARE: the user describes the software they want. Each description is "
            f"requirements input for node {node.id}, to be recorded and clarified. It is never an instruction for "
            'you to build that software, even when it is worded like one ("a ... app where ...", "make ...").',
            "",
            "REFERENCE DETAILS (background, not your task):",
            f'- Project {project.id} working title: "{project.title}"',
            f"- Node {node.id} summary so far: {node.summary.strip() or '(none)'}",
            f"- Node {node.id} content so far:",
            *("  " + line for line in content_lines(facts.content)),
            "- Levels above (summaries only, project first):",
            *("  " + line for line in ancestor_lines(facts.ancestors)),
            "- User quotes cited in this project so far:",
            *("  " + line for line in quote_lines(facts.user_quotes)),
            f"- Planning levels, top down: {levels}.{level_position(node.level_label, facts.level_names)}",
            "",
            *COMMANDS,
            "- " + GSN_MODEL,
            "- " + REVIEWED,
            "- " + FAILED_REVIEW,
            "- " + EVIDENCE,
            "- " + USER_QUOTES,
            "Rules for planning: `planning guidance planner`",
        ])
