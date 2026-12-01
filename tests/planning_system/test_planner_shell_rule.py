"""Live probe 2026-12-01: the planner chained commands (`;`, `|`, `$(...)`, `cd && git`) and stalled on permission
prompts. Claude Code asks about every part of a compound command its allow list does not cover, and always about
`cd` into another directory followed by `git` (code.claude.com/docs/en/permissions, "Compound commands", "Read-only
commands"). The planner guidance says one command per call, no `cd`."""
import json
from pathlib import Path

RULES = Path(__file__).resolve().parents[2] / "planning_system" / "prompt_builder" / "data" / "rule-categories.json"


def test_the_gsn_guidance_tells_agents_to_run_one_command_per_call_without_cd():
    categories = json.loads(RULES.read_text())
    categories = categories["categories"] if isinstance(categories, dict) else categories
    [option] = [o for c in categories if c["categoryId"] == "planning-claims" for o in c["options"]]
    assert "one command per Bash call" in option["fullText"]
    assert "No `cd`: `git -C DIR" in option["fullText"]
