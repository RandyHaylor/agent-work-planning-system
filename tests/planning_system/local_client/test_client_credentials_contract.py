"""client_credentials contract (build log #157, spec 05-spec-capture-key-hardening.md section 2): the capture key in
the OS keyring or a sealed (encrypted) file, never a plain file."""
from __future__ import annotations

import os
import stat

import pytest

from planning_system.contract import Invalid
from planning_system.local_client.client_credentials import (ENV_CAPTURE_SECRET, KeyringClientCredentials,
                                                             SealedFileClientCredentials,
                                                             UnavailableClientCredentials, client_credentials_for)
from planning_system.local_client.client_credentials.fakes import InMemoryClientCredentials, InMemoryKeyring


def _fake(tmp_path):
    return InMemoryClientCredentials()


def _keyring(tmp_path):
    return KeyringClientCredentials(InMemoryKeyring(), account="quote-key:/x")


def _sealed(tmp_path):
    return SealedFileClientCredentials(tmp_path, "operator-secret")


@pytest.fixture(params=[pytest.param(_fake, id="fake"), pytest.param(_keyring, id="keyring"),
                        pytest.param(_sealed, id="sealed")])
def make(request):
    return request.param


def test_absent_key_reads_none(make, tmp_path):
    assert make(tmp_path).read_quote_key() is None


def test_write_then_read(make, tmp_path):
    credentials = make(tmp_path)
    credentials.write_quote_key("qk-1")
    assert credentials.read_quote_key() == "qk-1"


def test_sealed_file_is_owner_only_and_never_plain(tmp_path):
    SealedFileClientCredentials(tmp_path, "operator-secret").write_quote_key("qk-secret-token")
    files = [f for f in tmp_path.rglob("*") if f.is_file()]
    assert files and all(stat.S_IMODE(os.stat(f).st_mode) == 0o600 for f in files)
    assert all(b"qk-secret-token" not in f.read_bytes() for f in files)


def test_sealed_file_with_another_secret_reads_none(tmp_path):
    SealedFileClientCredentials(tmp_path, "operator-secret").write_quote_key("qk-1")
    assert SealedFileClientCredentials(tmp_path, "other").read_quote_key() is None


def test_keyring_stores_under_the_capture_service_and_account():
    backend = InMemoryKeyring()
    KeyringClientCredentials(backend, account="quote-key:/home/a").write_quote_key("qk-1")
    assert backend.secrets == {("planning-system-capture", "quote-key:/home/a"): "qk-1"}


def test_unavailable_reads_none_and_refuses_to_store():
    credentials = UnavailableClientCredentials()
    assert credentials.read_quote_key() is None
    with pytest.raises(Invalid) as error:
        credentials.write_quote_key("qk-1")
    assert "keyring" in str(error.value) and ENV_CAPTURE_SECRET in str(error.value)


def test_selection_prefers_a_usable_keyring(tmp_path):
    chosen = client_credentials_for(tmp_path, {ENV_CAPTURE_SECRET: "s"}, keyring_backend=InMemoryKeyring())
    assert isinstance(chosen, KeyringClientCredentials)


def test_selection_falls_back_to_the_sealed_file(tmp_path):
    chosen = client_credentials_for(tmp_path, {ENV_CAPTURE_SECRET: "s"}, keyring_backend=None)
    assert isinstance(chosen, SealedFileClientCredentials)


def test_selection_with_neither_is_unavailable(tmp_path):
    assert isinstance(client_credentials_for(tmp_path, {}, keyring_backend=None), UnavailableClientCredentials)


def test_selection_account_names_the_client_home(tmp_path):
    backend = InMemoryKeyring()
    client_credentials_for(tmp_path, {}, keyring_backend=backend).write_quote_key("qk-1")
    assert backend.secrets == {("planning-system-capture", f"quote-key:{tmp_path.resolve()}"): "qk-1"}
