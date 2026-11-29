"""Summary of the maze test's reviews: counts by kind and status, then every failed review's reason (and findings).
Usage: uv run python -I scripts/live_maze_reviews.py"""
import json
import os
import subprocess
from collections import Counter
from pathlib import Path

WORK = Path("/tmp/maze-planner")
env = dict(os.environ)
for line in (WORK / "planner.env").read_text().splitlines():
    key, _, value = line.removeprefix("export ").partition("=")
    env[key] = value.strip("'")
state = json.loads((WORK / "state.json").read_text())
out = subprocess.run([str(Path(__file__).resolve().parents[1] / ".venv" / "bin" / "planning"), "review", "list",
                      "--project", str(state["project_id"])], env=env, capture_output=True, text=True, cwd=WORK)
reviews = json.loads(out.stdout)
print(dict(Counter((r["target_kind"], r["status"]) for r in reviews)))
for r in reviews:
    if r["status"] == "failed":
        print(f"- FAILED {r['target_kind']} node {r['node_id']} {r['content_reference_id']} {r['reason'][:400]}")
        for finding in r.get("findings") or []:
            print(f"    finding: {str(finding)[:300]}")
