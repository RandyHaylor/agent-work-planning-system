"""ProcessKiller: SIGTERM to every target at once, wait a short grace, SIGKILL whatever is left. A target is a
whole process group (pid = group id) or a single pid. Does not wait for anything to finish its work."""
from __future__ import annotations

import os
import signal
import time
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from ..process_liveness import is_alive, live_members
from .types import ALREADY_GONE, KILLED, NO_PID, TERMINATED

DEFAULT_GRACE_SECONDS = 3.0
POLL_SECONDS = 0.05

__all__ = ["KillTarget", "ProcessKiller", "live_members"]


@dataclass(frozen=True)
class KillTarget:
    pid: Optional[int]
    process_group: bool


class ProcessKiller:

    def __init__(self, grace_seconds: float = DEFAULT_GRACE_SECONDS, clock: Callable[[], float] = time.monotonic):
        self._grace_seconds = grace_seconds
        self._clock = clock

    def kill_all(self, targets: Sequence[KillTarget]) -> list[str]:
        """One outcome per target, in order."""
        outcomes: list[Optional[str]] = []
        for target in targets:
            if target.pid is None:
                outcomes.append(NO_PID)
            elif not self._signal(target, signal.SIGTERM):
                outcomes.append(ALREADY_GONE)
            else:
                outcomes.append(None)
        deadline = self._clock() + self._grace_seconds
        while self._clock() < deadline and any(o is None and _alive(t) for o, t in zip(outcomes, targets)):
            time.sleep(POLL_SECONDS)
        return [outcome or (KILLED if _alive(target) and self._signal(target, _SIGKILL) else TERMINATED)
                for outcome, target in zip(outcomes, targets)]

    @staticmethod
    def _signal(target: KillTarget, number: int) -> bool:
        """False when there was nothing to signal."""
        try:
            if target.process_group and hasattr(os, "killpg"):
                os.killpg(target.pid, number)
            else:
                os.kill(target.pid, number)
        except ProcessLookupError:
            return False
        except PermissionError:
            return False
        return True


_SIGKILL = getattr(signal, "SIGKILL", signal.SIGTERM)


def _alive(target: KillTarget) -> bool:
    return is_alive(target.pid, target.process_group)
