"""Live watchdog for task-framing runs (user 2026-11-28: "halt it once it is clear it's not following instruction
... Monitor live"). Every 3 s, for each sandbox dir matching PREFIX under /tmp/task-framing: if it has overbuilt
(an .html page, a three.js import, key controls, or rendering code outside its task), kill the `claude` process
whose cwd is that dir (its whole process group) and log it. Exits when no watched claude process is left.
Usage: python3 -I watch.py PREFIX   (e.g. worker-)"""
import os
import signal
import sys
import time
from pathlib import Path

SANDBOX = Path("/tmp/task-framing")
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "worker-"
LOG = SANDBOX / f"watch-{PREFIX.rstrip('-')}.log"
CODE = {".js", ".mjs", ".ts", ".html", ".py"}


def violations(directory: Path) -> list[str]:
    files = [p for p in directory.rglob("*") if p.is_file() and p.suffix in CODE and "node_modules" not in p.parts
             and not str(p.relative_to(directory)).startswith(("bin", ".claude"))]
    found = []
    for p in files:
        if p.suffix == ".html":
            found.append(f"html page {p.name}")
            continue
        try:
            text = p.read_text(errors="replace")
        except OSError:
            continue
        if "three" in text.lower() and "import" in text.lower():
            found.append(f"three.js import in {p.name}")
        if "keydown" in text or "ArrowLeft" in text:
            found.append(f"key controls in {p.name}")
        if "WebGLRenderer" in text or "PerspectiveCamera" in text:
            found.append(f"rendering in {p.name}")
    return found


def claude_processes() -> dict[Path, list[int]]:
    by_dir: dict[Path, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes().split(b"\0")
            cwd = Path(os.readlink(entry / "cwd"))
        except OSError:
            continue
        if cmd and Path(cmd[0].decode(errors="replace")).name == "claude" and cwd.parent == SANDBOX \
                and cwd.name.startswith(PREFIX):
            by_dir.setdefault(cwd, []).append(int(entry.name))
    return by_dir


def log(message: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} {message}"
    print(line, flush=True)
    with LOG.open("a") as out:
        out.write(line + "\n")


killed: set[Path] = set()
seen_any = False
deadline = time.monotonic() + 60
while True:
    running = claude_processes()
    seen_any = seen_any or bool(running)
    for directory, pids in running.items():
        bad = violations(directory)
        if bad and directory not in killed:
            for pid in pids:
                try:
                    os.killpg(os.getpgid(pid), signal.SIGTERM)
                except OSError:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except OSError:
                        pass
            killed.add(directory)
            log(f"HALTED {directory.name}: {'; '.join(bad[:4])}")
    if not running and (seen_any or time.monotonic() > deadline):
        log(f"done; halted {len(killed)}: {sorted(d.name for d in killed)}")
        break
    time.sleep(3)
