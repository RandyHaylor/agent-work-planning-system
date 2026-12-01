"""The capture key in the OS keyring through Python `keyring` (Linux: Secret Service / KWallet over D-Bus).
Build log #157. Out of the way, not a wall: any process of the same user with the session's D-Bus can ask the
keyring too."""
from __future__ import annotations

from typing import Any, Optional

from .interface import ClientCredentialsInterface

CAPTURE_SERVICE = "planning-system-capture"


class KeyringClientCredentials(ClientCredentialsInterface):
    """keyring_backend: a `keyring` backend (get_password / set_password)."""

    def __init__(self, keyring_backend: Any, account: str):
        self._backend, self._account = keyring_backend, account

    def read_quote_key(self) -> Optional[str]:
        return self._backend.get_password(CAPTURE_SERVICE, self._account) or None

    def write_quote_key(self, token: str) -> None:
        self._backend.set_password(CAPTURE_SERVICE, self._account, token)


def system_keyring() -> Optional[Any]:
    """The OS keyring backend when one is really usable: importable, priority > 0, not a plaintext / fail backend
    (keyrings.alt, keyring.backends.fail, a chainer with nothing behind it). None otherwise."""
    try:
        import keyring
        backend = keyring.get_keyring()
        module = type(backend).__module__
        if float(getattr(backend, "priority", 0)) <= 0 or module.startswith(("keyrings.alt", "keyring.backends.fail",
                                                                              "keyring.backends.null")):
            return None
        if module.startswith("keyring.backends.chainer") and not getattr(backend, "backends", ()):
            return None
        return backend
    except Exception:   # no keyring package, no D-Bus, a locked or broken backend: fall back
        return None
