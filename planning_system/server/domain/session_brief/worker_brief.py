"""worker_brief (private): the worker's start prompt (build log #71). Its task, the context above it, how to turn in."""
from __future__ import annotations

from .brief_sections import CLAIM_TAGS, EVIDENCE, ancestor_lines, content_lines
from .types import BriefFacts


class WorkerBrief:
    needs_user_quotes = False

    def render(self, facts: BriefFacts) -> str:
        task = facts.node
        return "\n".join([
            f'You are the WORKER for task {task.id}, "{task.title}".',
            "",
            "Your task:",
            task.summary.strip(),
            *content_lines(facts.content),
            "",
            "Context from above (summaries only, project first):",
            *ancestor_lines(facts.ancestors),
            "",
            f"Turn in your result under task {task.id} only:",
            f'  planning content add {task.id} --tags <tag> --text "... [ref:start-end]"',
            CLAIM_TAGS,
            EVIDENCE,
            "",
            "The planner reviews your turn-in. You can't mark the task done.",
            "Rules for writing content: `planning guidance worker`",
        ])
