from pathlib import Path

import os
import pytest

from laptopwatch.evidence_crypto import (
    CHUNK_BYTES,
    MAGIC,
    EvidenceCryptoError,
    decrypt_to_temp,
    encrypt_bytes,
    encrypted_size,
)

KEY = bytes(range(32))
PHOTO_ID = "a" * 32


def decrypt(path: Path, *, kind="photo", evidence_id=PHOTO_ID, key=KEY, temp_dir=None):
    return decrypt_to_temp(path, kind=kind, evidence_id=evidence_id,
                           key=key, temp_dir=temp_dir)


def test_multichunk_round_trip_and_size_accounting(tmp_path):
    original = (bytes(range(251)) * ((CHUNK_BYTES * 2 + 777) // 251 + 1))[:CHUNK_BYTES * 2 + 777]
    target = tmp_path / f"photo-{PHOTO_ID}.jpg.lwenc"
    stored_size = encrypt_bytes(original, target, kind="photo", evidence_id=PHOTO_ID, key=KEY)
    assert stored_size == encrypted_size(len(original))
    assert target.read_bytes().startswith(MAGIC)
    assert original[:128] not in target.read_bytes()

    recovered = decrypt(target, temp_dir=tmp_path / ".decrypted")
    try:
        assert recovered.read_bytes() == original
        assert recovered.parent == tmp_path / ".decrypted"
        if os.name == "posix":
            assert recovered.stat().st_mode & 0o777 == 0o600
            assert recovered.parent.stat().st_mode & 0o777 == 0o700
    finally:
        recovered.unlink(missing_ok=True)


def test_corrupt_chunk_and_wrong_identity_fail_authentication(tmp_path):
    target = tmp_path / "photo.lwenc"
    encrypt_bytes(b"private-photo-bytes", target, kind="photo", evidence_id=PHOTO_ID, key=KEY)

    blob = bytearray(target.read_bytes())
    first_cipher_byte = len(MAGIC) + 8 + 4
    blob[first_cipher_byte] ^= 0x01
    target.write_bytes(blob)
    with pytest.raises(EvidenceCryptoError, match="chunk failed authentication"):
        decrypt(target)

    target.unlink()
    encrypt_bytes(b"private-photo-bytes", target, kind="photo", evidence_id=PHOTO_ID, key=KEY)
    with pytest.raises(EvidenceCryptoError, match="chunk failed authentication"):
        decrypt(target, evidence_id="b" * 32)
    with pytest.raises(EvidenceCryptoError, match="chunk failed authentication"):
        decrypt(target, key=b"Z" * 32)


def test_truncation_and_trailing_data_fail_closed(tmp_path):
    target = tmp_path / "photo.lwenc"
    encrypt_bytes(b"private-photo-bytes", target, kind="photo", evidence_id=PHOTO_ID, key=KEY)
    original = target.read_bytes()

    target.write_bytes(original[:-1])
    with pytest.raises(EvidenceCryptoError, match="truncated"):
        decrypt(target)

    target.write_bytes(original + b"attacker-data")
    with pytest.raises(EvidenceCryptoError, match="trailing data"):
        decrypt(target)


def test_terminator_tamper_and_empty_input_fail_closed(tmp_path):
    target = tmp_path / "photo.lwenc"
    encrypt_bytes(b"private-photo-bytes", target, kind="photo", evidence_id=PHOTO_ID, key=KEY)
    blob = bytearray(target.read_bytes())
    blob[-1] ^= 0x80
    target.write_bytes(blob)
    with pytest.raises(EvidenceCryptoError, match="terminator failed authentication"):
        decrypt(target)

    empty = tmp_path / "empty.lwenc"
    with pytest.raises(EvidenceCryptoError, match="empty"):
        encrypt_bytes(b"", empty, kind="photo", evidence_id=PHOTO_ID, key=KEY)
    assert not empty.exists()


def test_destination_never_overwrites_existing_evidence(tmp_path):
    target = tmp_path / "photo.lwenc"
    target.write_bytes(b"existing")
    with pytest.raises(EvidenceCryptoError, match="already exists"):
        encrypt_bytes(b"replacement", target, kind="photo", evidence_id=PHOTO_ID, key=KEY)
    assert target.read_bytes() == b"existing"
