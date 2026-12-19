"""Chunked, authenticated encryption for desktop evidence files.

Each 1 MiB chunk is independently authenticated. A terminal authenticated
record binds the chunk count and detects truncation. Plaintext is only exposed
through a fully authenticated private temporary file.
"""
from __future__ import annotations

import io
import os
from pathlib import Path
import secrets
import tempfile
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"LWEV1"
PREFIX_BYTES = 12
CHUNK_BYTES = 1024 * 1024
TAG_BYTES = 16
MAX_COUNTER = (1 << 32) - 1


class EvidenceCryptoError(RuntimeError):
    """Evidence was malformed, truncated, altered or could not be secured."""


def _validate(kind: str, evidence_id: str, key: bytes) -> None:
    if kind not in {"photo", "video"}:
        raise EvidenceCryptoError("Unsupported evidence kind")
    if (not isinstance(evidence_id, str) or len(evidence_id) != 32 or
            any(ch not in "0123456789abcdef" for ch in evidence_id)):
        raise EvidenceCryptoError("Invalid evidence identifier")
    if not isinstance(key, bytes) or len(key) != 32:
        raise EvidenceCryptoError("Invalid evidence encryption key")


def encrypted_size(plaintext_size: int) -> int:
    if type(plaintext_size) is not int or plaintext_size < 1:
        raise ValueError("Evidence must contain at least one byte")
    chunks = (plaintext_size + CHUNK_BYTES - 1) // CHUNK_BYTES
    if chunks >= MAX_COUNTER:
        raise ValueError("Evidence is too large for the file format")
    return len(MAGIC) + PREFIX_BYTES + plaintext_size + chunks * (4 + TAG_BYTES) + 4 + TAG_BYTES


def _nonce(prefix: bytes, counter: int) -> bytes:
    if len(prefix) != PREFIX_BYTES or type(counter) is not int or not 0 <= counter <= MAX_COUNTER:
        raise EvidenceCryptoError("Invalid evidence nonce parameters")
    base = int.from_bytes(prefix, "big")
    value = base + counter
    if value >= (1 << (8 * PREFIX_BYTES)):
        raise EvidenceCryptoError("Evidence nonce counter overflow")
    return value.to_bytes(PREFIX_BYTES, "big")


def _aad(header: bytes, kind: str, evidence_id: str, counter: int, final: bool) -> bytes:
    return (
        header + b"\x00" + kind.encode("ascii") + b"\x00" +
        bytes.fromhex(evidence_id) + counter.to_bytes(4, "big") +
        (b"\x01" if final else b"\x00")
    )


def _read_full_chunk(source: BinaryIO) -> bytes:
    """Fill a standard chunk even when a stream returns short intermediate reads."""
    data = bytearray()
    while len(data) < CHUNK_BYTES:
        piece = source.read(CHUNK_BYTES - len(data))
        if piece is None:
            raise EvidenceCryptoError("Evidence source returned no read result")
        if not isinstance(piece, bytes):
            raise EvidenceCryptoError("Evidence source must return bytes")
        if not piece:
            break
        data.extend(piece)
    return bytes(data)


def encrypt_stream(source: BinaryIO, destination: Path, *,
                   kind: str, evidence_id: str, key: bytes) -> int:
    _validate(kind, evidence_id, key)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise EvidenceCryptoError("Evidence destination already exists")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.parent.is_symlink() or not destination.parent.is_dir():
        raise EvidenceCryptoError("Evidence destination directory is unsafe")
    fd, temp_name = tempfile.mkstemp(
        prefix=".laptopwatch-evidence-", suffix=".tmp", dir=destination.parent
    )
    temp_path = Path(temp_name)
    header = MAGIC + secrets.token_bytes(PREFIX_BYTES)
    cipher = AESGCM(key)
    counter = 0
    plaintext_size = 0
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as output:
            output.write(header)
            while True:
                chunk = _read_full_chunk(source)
                if not chunk:
                    break
                if counter >= MAX_COUNTER:
                    raise EvidenceCryptoError("Evidence exceeds the supported chunk count")
                nonce = _nonce(header[len(MAGIC):], counter)
                sealed = cipher.encrypt(
                    nonce, chunk, _aad(header, kind, evidence_id, counter, False)
                )
                output.write(len(sealed).to_bytes(4, "big"))
                output.write(sealed)
                plaintext_size += len(chunk)
                counter += 1
            if plaintext_size < 1:
                raise EvidenceCryptoError("Evidence source is empty")
            # Authenticated terminator: a missing, reordered or truncated file
            # cannot be mistaken for a complete recording.
            nonce = _nonce(header[len(MAGIC):], counter)
            final_tag = cipher.encrypt(
                nonce, b"", _aad(header, kind, evidence_id, counter, True)
            )
            output.write((0).to_bytes(4, "big"))
            output.write(final_tag)
            output.flush()
            os.fsync(output.fileno())
        # Hard-link publication is atomic and cannot overwrite a file that
        # appeared after the initial check (unlike os.replace).
        os.link(temp_path, destination)
        temp_path.unlink(missing_ok=True)
        if os.name == "posix":
            os.chmod(destination, 0o600)
        return destination.stat().st_size
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        temp_path.unlink(missing_ok=True)
        raise


def encrypt_bytes(data: bytes, destination: Path, *,
                  kind: str, evidence_id: str, key: bytes) -> int:
    if not isinstance(data, bytes):
        raise EvidenceCryptoError("Evidence must be bytes")
    return encrypt_stream(
        io.BytesIO(data), destination, kind=kind, evidence_id=evidence_id, key=key
    )


def encrypt_file(source_path: Path, destination: Path, *,
                 kind: str, evidence_id: str, key: bytes) -> int:
    source_path = Path(source_path)
    if source_path.is_symlink() or not source_path.is_file():
        raise EvidenceCryptoError("Evidence source is missing or unsafe")
    with source_path.open("rb") as source:
        return encrypt_stream(
            source, destination, kind=kind, evidence_id=evidence_id, key=key
        )


def _read_exact(source: BinaryIO, amount: int) -> bytes:
    parts = bytearray()
    while len(parts) < amount:
        chunk = source.read(amount - len(parts))
        if not chunk:
            raise EvidenceCryptoError("Encrypted evidence is truncated")
        parts.extend(chunk)
    return bytes(parts)


def decrypt_to_temp(source_path: Path, *, kind: str, evidence_id: str,
                    key: bytes, temp_dir: Path | None = None,
                    max_plaintext_bytes: int = 128 * 1024 * 1024) -> Path:
    """Fully authenticate evidence before returning a private plaintext file."""
    _validate(kind, evidence_id, key)
    if type(max_plaintext_bytes) is not int or max_plaintext_bytes < 1:
        raise EvidenceCryptoError("Invalid plaintext evidence limit")
    source_path = Path(source_path)
    if source_path.is_symlink() or not source_path.is_file():
        raise EvidenceCryptoError("Encrypted evidence is missing or unsafe")
    if source_path.stat().st_size > encrypted_size(max_plaintext_bytes):
        raise EvidenceCryptoError("Encrypted evidence exceeds the maximum supported size")
    output_dir = Path(temp_dir) if temp_dir is not None else source_path.parent
    output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if output_dir.is_symlink() or not output_dir.is_dir():
        raise EvidenceCryptoError("Private evidence temporary directory is unsafe")
    if os.name == "posix":
        os.chmod(output_dir, 0o700)
    fd, temp_name = tempfile.mkstemp(
        prefix="laptopwatch-evidence-",
        suffix=".jpg" if kind == "photo" else ".mp4",
        dir=output_dir,
    )
    temp_path = Path(temp_name)
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
    except Exception:
        os.close(fd)
        temp_path.unlink(missing_ok=True)
        raise
    cipher = AESGCM(key)
    plaintext_size = 0
    counter = 0
    short_chunk_seen = False
    try:
        with os.fdopen(fd, "wb") as output, source_path.open("rb") as source:
            header = _read_exact(source, len(MAGIC) + PREFIX_BYTES)
            if not header.startswith(MAGIC):
                raise EvidenceCryptoError("Encrypted evidence header is invalid")
            prefix = header[len(MAGIC):]
            while True:
                record_length = int.from_bytes(_read_exact(source, 4), "big")
                nonce = prefix + counter.to_bytes(4, "big")
                if record_length == 0:
                    final_tag = _read_exact(source, TAG_BYTES)
                    try:
                        cipher.decrypt(
                            nonce, final_tag, _aad(header, kind, evidence_id, counter, True)
                        )
                    except InvalidTag as exc:
                        raise EvidenceCryptoError("Encrypted evidence terminator failed authentication") from exc
                    if source.read(1):
                        raise EvidenceCryptoError("Encrypted evidence has trailing data")
                    break
                if short_chunk_seen:
                    raise EvidenceCryptoError("Encrypted evidence has data after a partial final chunk")
                if record_length <= TAG_BYTES or record_length > CHUNK_BYTES + TAG_BYTES:
                    raise EvidenceCryptoError("Encrypted evidence record length is invalid")
                sealed = _read_exact(source, record_length)
                try:
                    plaintext = cipher.decrypt(
                        nonce, sealed, _aad(header, kind, evidence_id, counter, False)
                    )
                except InvalidTag as exc:
                    raise EvidenceCryptoError("Encrypted evidence chunk failed authentication") from exc
                if not plaintext or len(plaintext) > CHUNK_BYTES:
                    raise EvidenceCryptoError("Encrypted evidence chunk is invalid")
                if plaintext_size + len(plaintext) > max_plaintext_bytes:
                    raise EvidenceCryptoError("Evidence exceeds the maximum supported plaintext size")
                output.write(plaintext)
                plaintext_size += len(plaintext)
                short_chunk_seen = len(plaintext) < CHUNK_BYTES
                counter += 1
                if counter >= MAX_COUNTER:
                    raise EvidenceCryptoError("Encrypted evidence exceeds the supported chunk count")
            if plaintext_size < 1:
                raise EvidenceCryptoError("Encrypted evidence is empty")
            output.flush()
            os.fsync(output.fileno())
        return temp_path
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
