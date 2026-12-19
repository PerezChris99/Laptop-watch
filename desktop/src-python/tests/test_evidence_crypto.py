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


def test_stream_short_reads_are_combined_into_standard_chunks(tmp_path):
    class ShortReader:
        def __init__(self, data):
            self.data = data
            self.offset = 0

        def read(self, size):
            if self.offset >= len(self.data):
                return b""
            count = min(97, size, len(self.data) - self.offset)
            chunk = self.data[self.offset:self.offset + count]
            self.offset += count
            return chunk

    import io
    from laptopwatch.evidence_crypto import encrypt_stream
    original = b"chunk-boundary" * (CHUNK_BYTES // 14 + 100)
    target = tmp_path / "short-read.lwenc"
    stored = encrypt_stream(
        ShortReader(original), target, kind="photo", evidence_id=PHOTO_ID, key=KEY,
    )
    assert stored == encrypted_size(len(original))
    recovered = decrypt(target)
    try:
        assert recovered.read_bytes() == original
    finally:
        recovered.unlink(missing_ok=True)


def test_middle_partial_chunk_and_plaintext_size_limit_are_rejected(tmp_path):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from laptopwatch.evidence_crypto import PREFIX_BYTES, _aad, TAG_BYTES

    # Build a correctly authenticated but non-canonical stream: a short chunk
    # followed by another record. The reader must reject it.
    header = MAGIC + b"12345678"
    cipher = AESGCM(KEY)
    first_nonce = header[len(MAGIC):] + (0).to_bytes(4, "big")
    first = cipher.encrypt(first_nonce, b"short", _aad(header, "photo", PHOTO_ID, 0, False))
    second_nonce = header[len(MAGIC):] + (1).to_bytes(4, "big")
    second = cipher.encrypt(second_nonce, b"second", _aad(header, "photo", PHOTO_ID, 1, False))
    final_nonce = header[len(MAGIC):] + (2).to_bytes(4, "big")
    final = cipher.encrypt(final_nonce, b"", _aad(header, "photo", PHOTO_ID, 2, True))
    malformed = tmp_path / "partial.lwenc"
    malformed.write_bytes(
        header + len(first).to_bytes(4, "big") + first +
        len(second).to_bytes(4, "big") + second + b"\\x00\\x00\\x00\\x00" + final
    )
    with pytest.raises(EvidenceCryptoError, match="partial final chunk"):
        decrypt(malformed)

    valid = tmp_path / "valid.lwenc"
    encrypt_bytes(b"more-than-ten-bytes", valid, kind="photo", evidence_id=PHOTO_ID, key=KEY)
    with pytest.raises(EvidenceCryptoError, match="maximum supported size"):
        decrypt_to_temp(valid, kind="photo", evidence_id=PHOTO_ID, key=KEY,
                        max_plaintext_bytes=10)
