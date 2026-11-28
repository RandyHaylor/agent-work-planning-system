"""Add another review loop to the running maze test (the review queue hands each review to one taker, SKIP LOCKED).
Uses the planner's credential to assign the standing review node to a new reviewer agent, then starts
`planning review serve --profile PROFILE` detached and registered in the run's client home.
Usage: uv run python -I scripts/live_maze_add_reviewer.py [profile]"""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

WORK = Path("/tmp/maze-planner")
PLANNING = str(Path(__file__).resolve().parents[1] / ".venv" / "bin" / "planning")
profile = sys.argv[1] if len(sys.argv) > 1 else "haiku"
env = dict(os.environ)
for line in (WORK / "planner.env").read_text().splitlines():
    key, _, value = line.removeprefix("export ").partition("=")
    env[key] = value.strip("'")
state = json.loads((WORK / "state.json").read_text())
agent = f"reviewer-{uuid.uuid4().hex[:8]}"


def planning(*args: str) -> dict:
    proc = subprocess.run([PLANNING, *args], env=env, capture_output=True, text=True, cwd=WORK)
    if proc.returncode != 0:
        raise SystemExit(proc.stderr)
    return json.loads(proc.stdout)


# One review task holds one reviewer: reassigning it cuts the old reviewer off (found 2026-11-28). Each extra
# reviewer gets its own standing review node (a side task, build log #75).
node = planning("nodes", "create", "--parent", str(state["project_id"]), "--title", f"citation review ({agent})",
                "--level", "build", "--summary", "Standing task: review cited claims.", "--labels", "review")
assigned = subprocess.run([PLANNING, "task", "assign", str(node["id"]), "--agent", agent, "--branch", "main"],
                          env=env, capture_output=True, text=True, cwd=WORK)
if assigned.returncode != 0:
    raise SystemExit(assigned.stderr)
planning("nodes", "state", str(node["id"]), "in_progress")
reviewer_env = {**env, "PLANNING_TOKEN": json.loads(assigned.stdout)["worker_token"]}
loop = subprocess.Popen([PLANNING, "review", "serve", "--project", str(state["project_id"]), "--profile", profile,
                         "--poll-seconds", "3"], cwd=WORK, env=reviewer_env, start_new_session=True,
                        stdout=open(WORK / f"review-loop-{agent}.log", "w"), stderr=subprocess.STDOUT)
state.setdefault("extra_review_loops", []).append(loop.pid)
(WORK / "state.json").write_text(json.dumps(state, indent=2))
print(json.dumps({"agent": agent, "profile": profile, "pid": loop.pid}))
