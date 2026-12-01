"""server_pid_file: `planning-server run` records its pid in <pid_dir>/server-<port>.pid so `planning-server teardown`
(same config) can stop exactly that server (roadmap step 10: "stopping a second server isn't covered")."""
from __future__ import annotations

import os
import signal
import time
from pathlib import Path
from typing import Optional

DEFAULT_PID_DIR = "run"


class ServerPidFile:

    def __init__(self, directory: Path, port: int):
        self.path = Path(directory) / f"server-{port}.pid"

    def write(self, pid: Optional[int] = None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(f"{pid or os.getpid()}\n")

    def remove(self) -> None:
        self.path.unlink(missing_ok=True)

    def stop(self, timeout_seconds: float = 20.0) -> Optional[int]:
        """SIGTERM the recorded server and wait for it to exit (SIGKILL after the timeout). Returns its pid, or None
        when no server was recorded or it had already exited. The pid file is removed either way."""
        pid = self._recorded_pid()
        self.remove()
        if pid is None or not _alive(pid):
            return None
        os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + timeout_seconds
        while _alive(pid) and time.monotonic() < deadline:
            time.sleep(0.1)
        if _alive(pid):
            os.kill(pid, signal.SIGKILL)
        return pid

    def _recorded_pid(self) -> Optional[int]:
        try:
            return int(self.path.read_text().strip())
        except (OSError, ValueError):
            return None


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:                                             # our own child that exited: reap it (not running)
        reaped, _status = os.waitpid(pid, os.WNOHANG)
        if reaped == pid:
            return False
    except ChildProcessError:                        # not our child
        pass
    try:                                             # someone else's exited, unreaped process
        return Path(f"/proc/{pid}/stat").read_text().split(") ")[-1][:1] != "Z"
    except OSError:
        return True
