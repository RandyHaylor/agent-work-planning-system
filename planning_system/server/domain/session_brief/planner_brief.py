"""planner_brief (private): the planner's start prompt (build log #71). The project, the node in hand, the levels,
the user quotes so far, and the commands that plan."""
from __future__ import annotations

from .brief_sections import CLAIM_TAGS, EVIDENCE, USER_QUOTES, ancestor_lines, content_lines, node_label, quote_lines
from .types import BriefFacts

COMMANDS = (
    "How to plan (planning CLI):",
    "- Add a node: `planning nodes create --parent <id> --title ... --level <level> --summary ...`",
    "- Add content: `planning content add <node> --tags <tag> --text \"... [ref:start-end]\"`",
    "- Open items: `planning content add <node> --tags open_items --text \"ASK USER: ...\"`; "
    "list them: `planning open-items --project <id>`",
    "- Tasks: `planning task assign <node> --agent <id> --branch <b>`, then "
    "`planning task start <node> --agent <id> --token <worker token> --dir <dir>`",
)


class PlannerBrief:
    needs_user_quotes = True

    def render(self, facts: BriefFacts) -> str:
        project, node = facts.project, facts.node
        levels = "; ".join(f"{i}. {name}" for i, name in enumerate(facts.level_names, 1)) or "(not loaded)"
        return "\n".join([
            f'You are the PLANNER for project {project.id}, "{project.title}".',
            "",
            f"Node you're working on now: {node_label(node)}",
            node.summary.strip(),
            *content_lines(facts.content),
            "",
            "Context from above (summaries only, project first):",
            *ancestor_lines(facts.ancestors),
            "",
            f"Planning levels, top down: {levels}",
            "",
            "User quotes cited in this project so far:",
            *quote_lines(facts.user_quotes),
            "",
            *COMMANDS,
            CLAIM_TAGS,
            EVIDENCE,
            USER_QUOTES,
            "",
            "Ask the user before deciding anything the quotes don't state; record the question as an open item.",
            "Rules for planning: `planning guidance planner`",
        ])
