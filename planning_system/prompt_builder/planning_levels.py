"""planning_levels: the planning level names, read from the shipped "Planning levels" rule (the numbered
top-level lines of its text), so a session brief can list them without carrying the whole rule set."""
from __future__ import annotations

import re

LEVELS_CATEGORY = "planning-process-levels"
_NUMBERED = re.compile(r"^\s{0,3}\d+\.\s+(?P<name>.+?)\s*$")


def planning_level_names(categories: list) -> tuple[str, ...]:
    """From GuidanceService.rules(): the first option of the levels category; () when it is missing."""
    for category in categories:
        if category.get("categoryId") == LEVELS_CATEGORY and category.get("options"):
            text = category["options"][0].get("fullText", "")
            return tuple(m["name"] for m in map(_NUMBERED.match, text.splitlines()) if m)
    return ()
