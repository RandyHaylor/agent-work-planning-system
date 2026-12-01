"""SubprocessCommandExecutor: runs any command (argv, no shell) and keeps stdout and stderr together, as a person
watching the terminal would see them. A shell pipeline is run as `sh -c "..."`."""
from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from planning_system.errors import Invalid

from .ports import CommandExecutorPort
from .types import CommandOutcome


class SubprocessCommandExecutor(CommandExecutorPort):

    def run(self, argv: Sequence[str], cwd: str) -> CommandOutcome:
        if not argv:
            raise Invalid("no command to run (give it after --)")
        started = datetime.now(timezone.utc)
        try:
            result = subprocess.run(list(argv), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace")
        except FileNotFoundError as error:
            raise Invalid(f"cannot run {argv[0]!r}: {error}") from None
        return CommandOutcome(tuple(argv), str(Path(cwd).resolve()), result.returncode, result.stdout, started,
                              datetime.now(timezone.utc))
