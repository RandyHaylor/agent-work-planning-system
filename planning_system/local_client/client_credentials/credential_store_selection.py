"""Picks where this install keeps its capture key (build log #157): the OS keyring when usable, else a sealed file
when the operator set PLANNING_CAPTURE_SECRET, else nowhere (storing is refused with how to set it up)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Optional

from planning_system.contract import Invalid

from .interface import ClientCredentialsInterface
from .keyring_client_credentials import KeyringClientCredentials, system_keyring
from .sealed_file_client_credentials import SealedFileClientCredentials

ENV_CAPTURE_SECRET = "PLANNING_CAPTURE_SECRET"
_SYSTEM = object()


class UnavailableClientCredentials(ClientCredentialsInterface):

    def read_quote_key(self) -> Optional[str]:
        return None

    def write_quote_key(self, token: str) -> None:
        raise Invalid("no place to keep the capture key: this machine has no usable OS keyring (Python `keyring`, "
                      f"e.g. GNOME Keyring over D-Bus) and {ENV_CAPTURE_SECRET} is not set. Set up one of the two "
                      "(RUNNING.md, step 2), then run the command again.")


def client_credentials_for(home: Path, environment: Mapping[str, str],
                           keyring_backend: Any = _SYSTEM) -> ClientCredentialsInterface:
    backend = system_keyring() if keyring_backend is _SYSTEM else keyring_backend
    if backend is not None:
        return KeyringClientCredentials(backend, account=f"quote-key:{Path(home).resolve()}")
    secret = environment.get(ENV_CAPTURE_SECRET)
    if secret:
        return SealedFileClientCredentials(home, secret)
    return UnavailableClientCredentials()
