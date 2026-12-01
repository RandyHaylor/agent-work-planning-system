"""The capture key in a Fernet-encrypted file (mode 0600) under the client home. The Fernet key comes from a secret
the operator sets in the client's environment (PLANNING_CAPTURE_SECRET); the file alone reveals nothing.
Build log #157."""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from .interface import ClientCredentialsInterface

SEALED_FILE_NAME = "capture-key.sealed"
OWNER_ONLY = 0o600


class SealedFileClientCredentials(ClientCredentialsInterface):

    def __init__(self, directory: Path, secret: str):
        self._directory = Path(directory)
        self._fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest()))

    @property
    def _file(self) -> Path:
        return self._directory / SEALED_FILE_NAME

    def read_quote_key(self) -> Optional[str]:
        try:
            return self._fernet.decrypt(self._file.read_bytes()).decode("utf-8") or None
        except (FileNotFoundError, InvalidToken):
            return None

    def write_quote_key(self, token: str) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        temporary = self._file.with_suffix(".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(self._fernet.encrypt(token.encode("utf-8")))
        os.chmod(temporary, OWNER_ONLY)
        os.replace(temporary, self._file)
