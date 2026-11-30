"""Show one maze-test node: its state, its Goal (N<id>: the goal statement, draft or review status) and every content
item: GSN elements with their id, type and review status, proposals (no type) as such. The node tree is the GSN
argument (build log #124).
Usage: uv run python -I scripts/live_maze_node.py NODE_ID"""
import json
import os
import subprocess
import sys
from pathlib import Path

WORK = Path("/tmp/maze-planner")
PLANNING = str(Path(__file__).resolve().parents[1] / ".venv" / "bin" / "planning")
env = dict(os.environ)
for line in (WORK / "planner.env").read_text().splitlines():
    key, _, value = line.removeprefix("export ").partition("=")
    env[key] = value.strip("'")


def planning(*args):
    out = subprocess.run([PLANNING, *args], env=env, capture_output=True, text=True, cwd=WORK)
    return json.loads(out.stdout) if out.stdout.strip() else out.stderr


def review_line(review) -> str:
    if not review:
        return "unreviewed"
    shown = f"{review.get('status')}{' (draft)' if review.get('draft') else ''}"
    if review.get("status") == "failed":
        shown += f"\n    reason: {str(review.get('reason'))[:300]}"
    return shown


node_id = int(sys.argv[1])
node = planning("nodes", "get", str(node_id))
print(f"node {node_id} [{node.get('state')}] {node.get('title')!r} assignee={node.get('assignee')}")
project = json.loads((WORK / "state.json").read_text())["project_id"]
argument = planning("argument", "show", "--project", str(project))
goal = {e["id"]: e for e in argument.get("elements", [])}.get(f"N{node_id}", {}) if isinstance(argument, dict) else {}
print(f"- [N{node_id} Goal] {goal.get('statement', '')!r}: {review_line(goal.get('review'))}")
items = planning("content", "list", str(node_id))
for item in items if isinstance(items, list) else []:
    text = str(item.get("text", ""))[:500]
    if item.get("element_id"):
        print(f"- [{item['element_id']} {item.get('gsn_type')}] {text!r}: {review_line(item.get('review'))}")
    else:
        print(f"- [proposal by {item.get('author')}] {text!r}")
