"""capture_signing (build log #158): the request format the local client's capture path sends to the two capture
routes, shared by api_client (signs) and the server's http_api (verifies).

Headers: X-Capture-Timestamp (unix seconds), X-Capture-Nonce (32 hex), X-Capture-Signature = hex HMAC-SHA256 keyed by
the bearer token over "METHOD\\nPATH\\nTIMESTAMP\\nNONCE\\n<sha256 hex of the body>". A request without them, with a
bad signature, a timestamp more than WINDOW_SECONDS off, or a nonce already seen is refused.

Raises the bar against ad-hoc calls (curl with the key); not airtight: whoever holds the key and knows this scheme
can sign, and the nonce memory is per server process."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from typing import Callable, Mapping, Optional

from planning_system.contract import Forbidden

CAPTURE_PATHS = frozenset({"/references/user-exchange", "/references/captured"})
HEADER_TIMESTAMP = "X-Capture-Timestamp"
HEADER_NONCE = "X-Capture-Nonce"
HEADER_SIGNATURE = "X-Capture-Signature"
WINDOW_SECONDS = 120
REFUSED = "capture request refused"


def _signature(token: str, method: str, path: str, body: bytes, timestamp: str, nonce: str) -> str:
    message = "\n".join([method.upper(), path, timestamp, nonce, hashlib.sha256(body).hexdigest()])
    return hmac.new(token.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def sign_capture_request(token: str, method: str, path: str, body: bytes, now: Optional[float] = None,
                         nonce: Optional[str] = None) -> dict[str, str]:
    timestamp = str(int(time.time() if now is None else now))
    nonce = nonce or secrets.token_hex(16)
    return {HEADER_TIMESTAMP: timestamp, HEADER_NONCE: nonce,
            HEADER_SIGNATURE: _signature(token, method, path, body, timestamp, nonce)}


class CaptureRequestVerifier:
    """clock: returns unix seconds. Remembers each accepted nonce for twice the window."""

    def __init__(self, clock: Callable[[], float] = time.time, window_seconds: int = WINDOW_SECONDS):
        self._clock, self._window = clock, window_seconds
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def verify(self, token: str, method: str, path: str, body: bytes, headers: Mapping[str, str]) -> None:
        lowered = {key.lower(): value for key, value in headers.items()}
        timestamp, nonce, signature = (lowered.get(h.lower()) for h in (HEADER_TIMESTAMP, HEADER_NONCE,
                                                                        HEADER_SIGNATURE))
        if not (timestamp and nonce and signature) or not timestamp.isdigit():
            raise Forbidden(REFUSED)
        now = self._clock()
        if abs(now - int(timestamp)) > self._window:
            raise Forbidden(REFUSED)
        if not hmac.compare_digest(signature, _signature(token, method, path, body, timestamp, nonce)):
            raise Forbidden(REFUSED)
        with self._lock:
            self._forget_before(now - 2 * self._window)
            if nonce in self._seen:
                raise Forbidden(REFUSED)
            self._seen[nonce] = now

    def remembered_nonces(self) -> int:
        return len(self._seen)

    def _forget_before(self, cutoff: float) -> None:
        for nonce in [n for n, seen in self._seen.items() if seen < cutoff]:
            del self._seen[nonce]
