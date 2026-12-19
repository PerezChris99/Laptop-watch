"""Deterministic tests use an in-memory credential-store contract.

Production never imports this fixture and still requires a supported native OS
credential-store backend. Tests must not write real keys to a developer account.
"""
import pytest

from laptopwatch import identity
from laptopwatch import evidence


class MemoryKeyring:
    def __init__(self):
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[(service, username)] = password


@pytest.fixture(autouse=True)
def fake_os_keyring(monkeypatch):
    backend = MemoryKeyring()
    monkeypatch.setattr(identity, "_get_keyring_api", lambda: backend)
    monkeypatch.setattr(evidence, "get_evidence_key", lambda state_dir: b"\x43" * 32)
    return backend
