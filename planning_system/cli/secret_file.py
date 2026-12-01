"""secret_file: a token file the planner keeps in its work directory (build log #148; roadmap step 9: "Where the
planner put things ... the worker token at `~/.config/`"). Created owner-only (0600) before the secret is written, so
the token never sits in a readable file and never has to be printed."""
from __future__ import annotations

import os
from pathlib import Path


def write_secret_file(path: Path, secret: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.chmod(path, 0o600)                      # an existing file keeps its old mode through O_CREAT
    with os.fdopen(descriptor, "w") as stream:
        stream.write(secret)


def read_secret_file(path: Path) -> str:
    return Path(path).read_text().strip()
