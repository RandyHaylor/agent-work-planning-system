"""worker_brief (private): the worker's start prompt (build log #71, #73, #74).
Framed like a trade on a building site (user 2026-11-28: "pour concrete for this under construction home - YOU ONLY
POUR CONCRETE PER THESE RULES. Here are details about the under construction home that may be relevant"):
the one job and its rules first; how-to-work lines that split craft (the worker's call) from scope (set by the
rules); a turn-in that can't be claimed without doing it; then the rest of the project as other people's work.
planning/experiments/task_framing: this layout built only its task 5/5 and turned in 5/5 (Haiku)."""
from __future__ import annotations

from .brief_sections import (EVIDENCE, FAILED_REVIEW, WORK_EVIDENCE, ancestor_lines, content_lines,
                             knowledge_base_lines)
from .types import BriefFacts


class WorkerBrief:
    needs_user_quotes = False
    needs_review_history = False

    def render(self, facts: BriefFacts) -> str:
        task, project = facts.node, facts.project
        job = task.title.strip().lower() or f"task {task.id}"
        return "\n".join([
            f'{task.summary.strip() or "(no summary)"} This is for the in-progress project "{project.title}".',
            f"YOU ONLY DO THIS ONE JOB ({job}, task {task.id}), PER THESE RULES:",
            *content_lines(facts.content),
            "",
            "How to work:",
            f"- Do the job itself: produce the {job}. How you do it is your craft and your call (tools, language "
            "idioms, internal structure, tests).",
            "- What the job must produce is set by the rules above. Don't change it, and don't add features.",
            "- Nothing else in the project is yours to build, even if the details below describe it.",
            *([f"- Work on branch {task.branch} (create it from main if it doesn't exist) and commit there; "
               "don't merge."] if task.branch else []),
            "- If you have to choose something other people's work will depend on (for example the name and shape "
            "of what you expose, or where it lives), make a sensible choice, do the job, and list that choice in "
            "your turn-in so the planner can confirm it with the user.",
            "- If a rule above looks wrong, don't work around it: raise it with `planning supplementary create --kind "
            "requirement_request --title ... --summary ...`, adding `--challenges <element id>` only when you "
            "dispute that element (a question or a request for clarification gets no --challenges).",
            f"- The job is not finished until it is handed over: run `planning content add {task.id} ...` saying "
            "what you built, where it is, how you checked it, and citing the rules' quotes. That command returns a "
            "reference id; your final message must quote that id. No id means not handed over, whatever you built. "
            "Your turn-in is a proposal: the planner checks it and writes the real elements; you can't mark it done.",
            "- Evidence for your turn-in: every claim about your work (tests pass, files written, what you "
            "checked) needs a citation. Save the test run's output to a file, `planning load <file> --strategy "
            "text_passthrough` (keeps every line; also use it for source files you cite), then "
            "`planning cite <reader-id> <start> <end>` the lines that show the result, and put that "
            "[ref:start-end] after the claim. The planner checks every claim against its citations.",
            f'  planning content add {task.id} --text "... [ref:start-end]"',
            "",
            f'Details about the in-progress project "{project.title}" that may be relevant to your job '
            "(other people's work; for your information only):",
            *ancestor_lines(facts.ancestors),
            "",
            *knowledge_base_lines(facts.knowledge_bases, task.id, planner=False),
            "COMMANDS:",
            f"- Read your task's items back (id, text, author, latest review): `planning content list {task.id}`",
            "- " + FAILED_REVIEW,
            "- " + EVIDENCE,
            "- " + WORK_EVIDENCE,
            f"Rules for this task (from its preset): `planning guidance worker --node {task.id}`",
        ])
