"""Show one maze-test node: its state and every content item with tags and review status (from the review list).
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


node_id = int(sys.argv[1])
node = planning("nodes", "get", str(node_id))
print(f"node {node_id} [{node.get('state')}] {node.get('title')!r} assignee={node.get('assignee')}")
project = json.loads((WORK / "state.json").read_text())["project_id"]
for r in planning("review", "list", "--project", str(project)):
    if r["node_id"] == node_id and r["target_kind"] == "content":
        ref = planning("references", "get", r["content_reference_id"])
        text = ref.get("text", "") if isinstance(ref, dict) else str(ref)
        print(f"- [{r['target_kind']}] review {r['status']}: {text[:500]!r}")
        if r["status"] == "failed":
            print(f"    reason: {r['reason'][:300]}")
