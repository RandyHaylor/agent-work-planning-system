"""Live watchdog for the maze test (user 2026-11-28: "halt it once it is clear it's not following instruction ...
Monitor live"). The PLANNER must not build: if any app file (.html/.js/.mjs/.ts/.css/package.json) appears in the
planner's work folder (outside client-home, bin, .claude and worker task dirs), kill the tmux session `maze` and log
it. Worker task folders are listed in WORKER_DIRS_FILE (one path per line) and are not the planner's.
Exits when the tmux session is gone. Usage: python3 -I scripts/live_maze_watch.py"""
import subprocess
import time
from pathlib import Path

WORK = Path("/tmp/maze-planner")
LOG = WORK / "watch.log"
WORKER_DIRS_FILE = WORK / "worker-dirs.txt"
APP_SUFFIXES = {".html", ".js", ".mjs", ".ts", ".css"}
SKIP = {"client-home", "bin", ".claude", "node_modules"}


def worker_dirs() -> list[Path]:
    if not WORKER_DIRS_FILE.exists():
        return []
    return [Path(line.strip()) for line in WORKER_DIRS_FILE.read_text().splitlines() if line.strip()]


def planner_app_files() -> list[str]:
    exempt = worker_dirs()
    found = []
    for path in WORK.rglob("*"):
        if not path.is_file() or SKIP & set(path.relative_to(WORK).parts):
            continue
        if any(path.is_relative_to(d) for d in exempt):
            continue
        if path.suffix in APP_SUFFIXES or path.name == "package.json":
            found.append(str(path.relative_to(WORK)))
    return found


def session_alive() -> bool:
    return subprocess.run(["tmux", "has-session", "-t", "maze"], capture_output=True).returncode == 0


def log(message: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} {message}"
    print(line, flush=True)
    with LOG.open("a") as out:
        out.write(line + "\n")


log("watching")
while session_alive():
    bad = planner_app_files()
    if bad:
        subprocess.run(["tmux", "kill-session", "-t", "maze"])
        log(f"HALTED planner: wrote app files {bad[:6]}")
        break
    time.sleep(2)
log("done")
