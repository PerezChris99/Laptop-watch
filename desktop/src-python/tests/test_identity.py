from datetime import datetime, timezone
from pathlib import Path
import os
import uuid

from cryptography import x509
import pytest

from laptopwatch.cli import main
from laptopwatch.identity import (
    _create_certificate, _private_file, _private_pem,
    create_tls_runtime_file, get_audit_key, initialize_identity,
)
from laptopwatch.security import b64url
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def test_tls_identity_pinned_and_stable(tmp_path):
    first = initialize_identity(tmp_path)
    second = initialize_identity(tmp_path)
    assert first == second
    for name in ('audit', 'tls'):
        encrypted = tmp_path / f'{name}_key.lwkey'
        assert encrypted.is_file()
        assert b'PRIVATE KEY' not in encrypted.read_bytes()
        assert not (tmp_path / f'{name}_key.pem').exists()
    assert len(first['tls_fingerprint_sha256']) == 64
    cert = x509.load_pem_x509_certificate((tmp_path / 'tls_cert.pem').read_bytes())
    assert cert.not_valid_after_utc > datetime.now(timezone.utc)
    assert len(first['audit_pubkey_hex']) == 64


def test_missing_key_in_bundle_fails_closed(tmp_path):
    initialize_identity(tmp_path)
    (tmp_path / 'audit_key.lwkey').unlink()
    with pytest.raises(RuntimeError, match='(?i)partially provisioned'):
        initialize_identity(tmp_path)


def test_local_manual_pairing_accepts_explicit_approval(tmp_path, monkeypatch):
    initialize_identity(tmp_path)
    key = Ed25519PrivateKey.generate()
    device = str(uuid.uuid4())
    pub = b64url(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    monkeypatch.setattr('builtins.input', lambda prompt: 'PAIR')
    assert main(['--state-dir', str(tmp_path), 'pair', '--device-id', device,
                 f'--public-key-b64url={pub}']) == 0
    assert (tmp_path / 'audit.jsonl').exists()
    assert main(['--state-dir', str(tmp_path), 'revoke', '--device-id', device]) == 0
    assert len((tmp_path / 'audit.jsonl').read_text().splitlines()) == 2


def test_local_pairing_denied_without_approval(tmp_path, monkeypatch):
    initialize_identity(tmp_path)
    key = Ed25519PrivateKey.generate()
    device = str(uuid.uuid4())
    pub = b64url(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    monkeypatch.setattr('builtins.input', lambda prompt: 'NO')
    assert main(['--state-dir', str(tmp_path), 'pair', '--device-id', device,
                 f'--public-key-b64url={pub}']) == 1


def test_legacy_pem_identity_migrates_without_changing_public_identity(tmp_path):
    from cryptography.hazmat.primitives.asymmetric import ec
    audit_key = Ed25519PrivateKey.generate()
    tls_key = ec.generate_private_key(ec.SECP256R1())
    _private_file(tmp_path / 'audit_key.pem', _private_pem(audit_key))
    _private_file(tmp_path / 'tls_key.pem', _private_pem(tls_key))
    _private_file(
        tmp_path / 'tls_cert.pem',
        _create_certificate(tls_key).public_bytes(Encoding.PEM),
    )

    result = initialize_identity(tmp_path)
    assert result['audit_pubkey_hex'] == audit_key.public_key().public_bytes(
        Encoding.Raw, PublicFormat.Raw
    ).hex()
    assert get_audit_key(tmp_path).public_key().public_bytes(
        Encoding.Raw, PublicFormat.Raw
    ) == audit_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    for name in ('audit', 'tls'):
        assert (tmp_path / f'{name}_key.lwkey').is_file()
        assert not (tmp_path / f'{name}_key.pem').exists()


def test_private_key_envelope_rejects_tampering(tmp_path):
    initialize_identity(tmp_path)
    path = tmp_path / 'audit_key.lwkey'
    data = bytearray(path.read_bytes())
    data[-1] ^= 0x01
    path.write_bytes(data)
    with pytest.raises(RuntimeError, match='Encrypted audit private key'):
        initialize_identity(tmp_path)


def test_tls_runtime_key_file_is_temporary_and_owner_only(tmp_path):
    initialize_identity(tmp_path)
    path = create_tls_runtime_file(tmp_path)
    try:
        assert path.is_file()
        assert b'-----BEGIN PRIVATE KEY-----' in path.read_bytes()
        if os.name == 'posix':
            assert path.stat().st_mode & 0o777 == 0o600
    finally:
        path.unlink(missing_ok=True)


def test_identity_fails_closed_if_native_keyring_is_unavailable(tmp_path, monkeypatch):
    from laptopwatch import identity
    def unavailable():
        raise RuntimeError('Native OS credential store is unavailable')
    monkeypatch.setattr(identity, '_get_keyring_api', unavailable)
    with pytest.raises(RuntimeError, match='credential store is unavailable'):
        initialize_identity(tmp_path)
    assert not (tmp_path / 'audit_key.lwkey').exists()
    assert not (tmp_path / 'tls_key.lwkey').exists()
