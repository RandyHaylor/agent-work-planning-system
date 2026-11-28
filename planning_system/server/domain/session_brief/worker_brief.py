"""worker_brief (private): the worker's start prompt (build log #71, #73). Task first (what to produce, when it's
done, how to turn in), then reference details labelled as background, then the commands."""
from __future__ import annotations

from .brief_sections import CLAIM_TAGS, EVIDENCE, ancestor_lines, content_lines
from .types import BriefFacts


class WorkerBrief:
    needs_user_quotes = False

    def render(self, facts: BriefFacts) -> str:
        task = facts.node
        return "\n".join([
            f'YOUR TASK (your only output this session): task {task.id}, "{task.title}".',
            task.summary.strip() or "(no summary)",
            "What this task's content requires (meet it; the citations are the evidence behind it):",
            *("  " + line for line in content_lines(facts.content)),
            "- Produce only what this task asks for. Nothing from the reference details below is work for you.",
            "- Anything this task doesn't state that you would have to guess: turn it in as an open item "
            "(`ASK USER: ...` or `RESEARCH: ...`) instead of deciding it.",
            f"- Done when your result is turned in under task {task.id}:",
            f'  planning content add {task.id} --tags <tag> --text "... [ref:start-end]"',
            "- The planner reviews your turn-in. You can't mark the task done.",
            "",
            "REFERENCE DETAILS (background, not your task): the levels above describe the wider project. They are "
            "context for this task, not work for you.",
            *ancestor_lines(facts.ancestors),
            "",
            "COMMANDS:",
            "- " + CLAIM_TAGS,
            "- " + EVIDENCE,
            "Rules for writing content: `planning guidance worker`",
        ])
