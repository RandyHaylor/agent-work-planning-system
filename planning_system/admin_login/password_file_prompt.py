"""password_file_prompt: the admin password from a file the user wrote, for a machine with no display (roadmap
step 10: "There is no admin login without a display"). One attempt: a wrong password fails, it is never retried."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .interface import PasswordPrompt
from .types import LoginFailed


class PasswordFilePrompt(PasswordPrompt):

    def __init__(self, path: Path):
        self._path = Path(path)
        self._asked = False

    def ask(self, message: str) -> Optional[str]:
        if self._asked:
            raise LoginFailed(f"the password in {self._path} was refused")
        self._asked = True
        return self._path.read_text().strip()
