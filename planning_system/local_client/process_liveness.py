"""process_liveness: is a process (or any member of a process group) alive? Linux reads /proc so exited-but-unreaped
processes (zombies) don't count; elsewhere a signal-0 probe. Used by `planning halt` and by `planning task list`
(build log #68, #76). Depends on nothing else in the project."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator, Optional


def is_alive(pid: Optional[int], process_group: bool) -> bool:
    if pid is None:
        return False
    if Path("/proc/self/stat").exists():
        return any(True for _ in live_members(pid)) if process_group else _live_pid(pid)
    try:
        if process_group and hasattr(os, "killpg"):
            os.killpg(pid, 0)
        else:
            os.kill(pid, 0)
    except OSError:
        return False
    return True


def live_members(process_group: int) -> Iterator[int]:
    """pids of non-zombie processes in the group (Linux /proc)."""
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        stat = _stat_fields(entry)
        if stat is not None and stat[2] != "Z" and int(stat[4]) == process_group:
            yield int(entry.name)


def _live_pid(pid: int) -> bool:
    stat = _stat_fields(Path("/proc") / str(pid))
    return stat is not None and stat[2] != "Z"


def _stat_fields(entry: Path) -> Optional[list[str]]:
    """/proc/<pid>/stat split after the command name (which may hold spaces): [pid, comm, state, ppid, pgrp, ...]."""
    try:
        text = (entry / "stat").read_text()
    except OSError:
        return None
    head, _, tail = text.rpartition(")")
    pid, _, comm = head.partition(" (")
    return [pid, comm, *tail.split()]
