"""branch_naming: the default branch of a task (build log #91): task/<node id>-<slug of its title>, so each task
gets its own branch without the planner having to invent one."""
import re

SLUG_CHARS = 40


def default_branch(node) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", node.title.lower()).strip("-")[:SLUG_CHARS].rstrip("-")
    return f"task/{node.id}-{slug}" if slug else f"task/{node.id}"
