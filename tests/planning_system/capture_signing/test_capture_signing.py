"""capture_signing (build log #158, spec 05-spec-capture-key-hardening.md section 3): capture requests carry a
timestamped, nonce'd HMAC over method, path and body, keyed by the bearer token; anything else is refused."""
import pytest

from planning_system.capture_signing import (CAPTURE_PATHS, HEADER_NONCE, HEADER_SIGNATURE, HEADER_TIMESTAMP,
                                             CaptureRequestVerifier, sign_capture_request)
from planning_system.contract import Forbidden

BODY = b'{"origin": "command_run", "text": "ok"}'
PATH = "/references/captured"


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def signed(token="qk-1", body=BODY, now=1_000_000.0, nonce="ab" * 16):
    return sign_capture_request(token, "POST", PATH, body, now=now, nonce=nonce)


def test_1_capture_paths_are_the_two_capture_routes():
    assert CAPTURE_PATHS == frozenset({"/references/user-exchange", "/references/captured"})


def test_2_a_signed_request_passes():
    CaptureRequestVerifier(Clock()).verify("qk-1", "POST", PATH, BODY, signed())


def test_3_headers_are_timestamp_nonce_signature():
    headers = signed()
    assert set(headers) == {HEADER_TIMESTAMP, HEADER_NONCE, HEADER_SIGNATURE}
    assert headers[HEADER_TIMESTAMP] == "1000000" and len(headers[HEADER_SIGNATURE]) == 64


def test_4_a_fresh_nonce_is_made_when_none_is_given():
    a = sign_capture_request("qk-1", "POST", PATH, BODY, now=1.0)
    b = sign_capture_request("qk-1", "POST", PATH, BODY, now=1.0)
    assert a[HEADER_NONCE] != b[HEADER_NONCE] and len(a[HEADER_NONCE]) == 32


@pytest.mark.parametrize("token, method, path, body, headers", [
    ("qk-1", "POST", PATH, BODY, {}),                                                  # an ad-hoc call
    ("qk-2", "POST", PATH, BODY, signed()),                                            # another key
    ("qk-1", "POST", PATH, b'{"origin": "command_run", "text": "faked"}', signed()),   # body changed
    ("qk-1", "POST", "/references/user-exchange", BODY, signed()),                     # other route
    ("qk-1", "POST", PATH, BODY, {**signed(), HEADER_SIGNATURE: "0" * 64}),
    ("qk-1", "POST", PATH, BODY, {**signed(), HEADER_TIMESTAMP: "soon"}),
])
def test_5_anything_else_is_refused(token, method, path, body, headers):
    with pytest.raises(Forbidden):
        CaptureRequestVerifier(Clock()).verify(token, method, path, body, headers)


@pytest.mark.parametrize("skew", [-121, 121])
def test_6_a_stale_or_future_timestamp_is_refused(skew):
    with pytest.raises(Forbidden):
        CaptureRequestVerifier(Clock(1_000_000.0 + skew)).verify("qk-1", "POST", PATH, BODY, signed())


def test_7_a_replayed_nonce_is_refused():
    verifier = CaptureRequestVerifier(Clock())
    verifier.verify("qk-1", "POST", PATH, BODY, signed())
    with pytest.raises(Forbidden):
        verifier.verify("qk-1", "POST", PATH, BODY, signed())


def test_8_seen_nonces_are_forgotten_after_the_window():
    clock = Clock()
    verifier = CaptureRequestVerifier(clock)
    verifier.verify("qk-1", "POST", PATH, BODY, signed())
    clock.now += 500
    verifier.verify("qk-1", "POST", PATH, BODY, signed(now=clock.now, nonce="cd" * 16))
    assert verifier.remembered_nonces() == 1
