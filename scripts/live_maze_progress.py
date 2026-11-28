"""Compact maze-test progress: wait up to N seconds (until the planner asks a question or the wait ends), then print
the state of every node from FIRST to LAST, review counts, the repo's commits, and the planner screen's last lines.
Usage: uv run python -I scripts/live_maze_progress.py [seconds] [first] [last]"""
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

WORK = Path("/tmp/maze-planner")
PLANNING = str(Path(__file__).resolve().parents[1] / ".venv" / "bin" / "planning")
seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 540
first, last = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (14, 27)
env = dict(os.environ)
for line in (WORK / "planner.env").read_text().splitlines():
    key, _, value = line.removeprefix("export ").partition("=")
    env[key] = value.strip("'")


def pane() -> str:
    return subprocess.run(["tmux", "capture-pane", "-p", "-t", "maze", "-S", "-40"], capture_output=True,
                          text=True).stdout


def planning(*args):
    out = subprocess.run([PLANNING, *args], env=env, capture_output=True, text=True, cwd=WORK)
    try:
        return json.loads(out.stdout)
    except ValueError:
        return {}


deadline = time.monotonic() + seconds
while time.monotonic() < deadline:
    text = pane()
    if "Enter to select" in text or not subprocess.run(["tmux", "has-session", "-t", "maze"]).returncode == 0:
        break
    time.sleep(10)
states = []
for node_id in range(first, last + 1):
    node = planning("nodes", "get", str(node_id))
    states.append(f"{node_id}:{node.get('state', '?')[:4]}")
print(" ".join(states))
reviews = planning("review", "list", "--project", "1")
print("reviews:", dict(Counter(r["status"] for r in reviews)) if isinstance(reviews, list) else reviews)
log = subprocess.run(["git", "-C", "/tmp/maze-app", "log", "--oneline", "-6"], capture_output=True, text=True)
print(log.stdout.strip())
lines = [line.rstrip() for line in pane().splitlines() if line.strip()]
print("\n".join(lines[-14:]))
