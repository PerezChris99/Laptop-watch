"""OS-keyring-backed desktop identity and encrypted private-key storage.

Long-lived audit and TLS private keys are encrypted with AES-256-GCM. Their
wrapping key is stored only in a native OS credential store. There is no
plaintext-file fallback; an unavailable or unsupported keyring is a hard error.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import base64
import ipaddress
import os
from pathlib import Path
import secrets
import sys
import tempfile
import uuid

from cryptography import x509
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.x509.oid import NameOID

_MAGIC = b"LWKEY1"
_SERVICE = "com.kc.laptopwatch.desktop-identity.v1"
_INSTANCE_FILE = "keyring-instance-id"
_KEYS = {
    "audit": "audit_key.lwkey",
    "tls": "tls_key.lwkey",
}
_LEGACY = {
    "audit": "audit_key.pem",
    "tls": "tls_key.pem",
}


def _private_file(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if os.name == "posix":
        os.chmod(path, 0o600)


def _get_keyring_api():
    """Return only a supported native backend; reject null and file backends."""
    try:
        import keyring
        backend = keyring.get_keyring()
    except Exception as exc:
        raise RuntimeError("Native OS credential store is unavailable") from exc

    module = backend.__class__.__module__
    priority = getattr(backend, "priority", 0)
    if not isinstance(priority, (int, float)) or priority <= 0:
        raise RuntimeError("Native OS credential store has no usable backend")

    if sys.platform == "win32":
        supported = module.startswith("keyring.backends.Windows")
    elif sys.platform == "darwin":
        supported = module.startswith("keyring.backends.macOS")
    elif sys.platform.startswith("linux"):
        # Ship and support the pure-Python Secret Service backend. KWallet's
        # dbus-python bindings are system-specific and are not bundled here.
        supported = module.startswith("keyring.backends.SecretService")
    else:
        supported = False
    if not supported:
        raise RuntimeError(
            "LaptopWatch requires Windows Credential Locker, macOS Keychain, "
            "or Linux Secret Service/KWallet; insecure keyring backends are refused"
        )
    return keyring


def _instance_id(state_dir: Path) -> str:
    path = state_dir / _INSTANCE_FILE
    if path.exists():
        try:
            value = path.read_text(encoding="ascii").strip()
            if str(uuid.UUID(value)) != value:
                raise ValueError("non-canonical instance id")
            return value
        except (OSError, ValueError) as exc:
            raise RuntimeError("Desktop keyring instance identity is invalid") from exc
    value = str(uuid.uuid4())
    try:
        _private_file(path, value.encode("ascii") + b"\n")
    except FileExistsError:
        return _instance_id(state_dir)
    return value


def _master_key(state_dir: Path, *, create: bool) -> bytes:
    api = _get_keyring_api()
    instance = _instance_id(state_dir)
    try:
        stored = api.get_password(_SERVICE, instance)
        if stored is None:
            if not create:
                raise RuntimeError("Desktop identity wrapping key is missing from the OS credential store")
            raw = secrets.token_bytes(32)
            stored = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
            api.set_password(_SERVICE, instance, stored)
            confirm = api.get_password(_SERVICE, instance)
            if confirm != stored:
                raise RuntimeError("OS credential store did not persist the desktop identity key")
        if not isinstance(stored, str) or len(stored) > 128:
            raise RuntimeError("Desktop identity wrapping key is malformed")
        raw = base64.urlsafe_b64decode(stored + "=" * (-len(stored) % 4))
        if (len(raw) != 32 or
                base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=") != stored):
            raise RuntimeError("Desktop identity wrapping key has an invalid encoding")
        return raw
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError("Could not access the native OS credential store") from exc


def _aad(name: str) -> bytes:
    if name not in _KEYS:
        raise ValueError("Unknown private identity key")
    return b"LaptopWatch:private-identity:v1:" + name.encode("ascii")


def _encrypt_private(path: Path, name: str, pem: bytes, master: bytes) -> None:
    nonce = secrets.token_bytes(12)
    encrypted = _MAGIC + nonce + AESGCM(master).encrypt(nonce, pem, _aad(name))
    _private_file(path, encrypted)


def _decrypt_private(path: Path, name: str, master: bytes) -> bytes:
    try:
        blob = path.read_bytes()
        if len(blob) < len(_MAGIC) + 12 + 16 or not blob.startswith(_MAGIC):
            raise ValueError("private key envelope header invalid")
        nonce_start = len(_MAGIC)
        nonce = blob[nonce_start:nonce_start + 12]
        ciphertext = blob[nonce_start + 12:]
        return AESGCM(master).decrypt(nonce, ciphertext, _aad(name))
    except (OSError, ValueError, InvalidTag) as exc:
        raise RuntimeError(f"Encrypted {name} private key is missing, corrupt, or unauthentic") from exc


def _private_pem(key) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _create_certificate(tls_key: ec.EllipticCurvePrivateKey) -> x509.Certificate:
    now = datetime.now(timezone.utc)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "LaptopWatch Desktop")])
    return (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(tls_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=90))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
            ]),
            critical=False,
        )
        .sign(tls_key, hashes.SHA256())
    )


def _load_identity_key(name: str, path: Path, master: bytes):
    pem = _decrypt_private(path, name, master)
    key = serialization.load_pem_private_key(pem, password=None)
    if name == "audit" and not isinstance(key, ed25519.Ed25519PrivateKey):
        raise RuntimeError("Desktop audit identity key type mismatch")
    if name == "tls" and (
        not isinstance(key, ec.EllipticCurvePrivateKey) or
        not isinstance(key.curve, ec.SECP256R1)
    ):
        raise RuntimeError("Desktop TLS identity key type mismatch")
    return key


def initialize_identity(state_dir: Path) -> dict[str, str]:
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        os.chmod(state_dir, 0o700)

    cert_path = state_dir / "tls_cert.pem"
    encrypted = {name: state_dir / filename for name, filename in _KEYS.items()}
    legacy = {name: state_dir / filename for name, filename in _LEGACY.items()}
    has_any = cert_path.exists() or any(path.exists() for path in (*encrypted.values(), *legacy.values()))

    if not has_any:
        master = _master_key(state_dir, create=True)
        audit_key = ed25519.Ed25519PrivateKey.generate()
        tls_key = ec.generate_private_key(ec.SECP256R1())
        _encrypt_private(encrypted["audit"], "audit", _private_pem(audit_key), master)
        _encrypt_private(encrypted["tls"], "tls", _private_pem(tls_key), master)
        _private_file(cert_path, _create_certificate(tls_key).public_bytes(serialization.Encoding.PEM))
    else:
        if not cert_path.is_file():
            raise RuntimeError("Partially provisioned desktop identity; certificate is missing")
        if any(path.exists() for path in encrypted.values()):
            master = _master_key(state_dir, create=False)
        else:
            # One-time migration of existing plaintext PEM keys. The old files
            # are retained if keyring provisioning or encryption fails.
            master = _master_key(state_dir, create=True)

        for name in ("audit", "tls"):
            encrypted_path, legacy_path = encrypted[name], legacy[name]
            if encrypted_path.exists():
                recovered = _decrypt_private(encrypted_path, name, master)
                if legacy_path.exists() and recovered != legacy_path.read_bytes():
                    raise RuntimeError(f"Legacy and encrypted {name} keys do not match")
            elif legacy_path.is_file():
                recovered = legacy_path.read_bytes()
                _encrypt_private(encrypted_path, name, recovered, master)
            else:
                raise RuntimeError("Partially provisioned desktop identity; private key is missing")

        # Verify both encrypted keys before removing migrated plaintext originals.
        audit_key = _load_identity_key("audit", encrypted["audit"], master)
        tls_key = _load_identity_key("tls", encrypted["tls"], master)
        for old in legacy.values():
            if old.exists():
                old.unlink()

    audit_key = _load_identity_key("audit", encrypted["audit"], master)
    tls_key = _load_identity_key("tls", encrypted["tls"], master)
    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    if cert.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    ) != tls_key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    ):
        raise RuntimeError("Desktop TLS certificate does not match its protected private key")
    if cert.not_valid_after_utc <= datetime.now(timezone.utc):
        raise RuntimeError("TLS certificate expired; rotate by an explicit re-pairing procedure")

    return {
        "tls_fingerprint_sha256": sha256(
            cert.public_bytes(serialization.Encoding.DER)
        ).hexdigest(),
        "audit_pubkey_hex": audit_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        ).hex(),
    }


def get_audit_key(state_dir: Path) -> ed25519.Ed25519PrivateKey:
    state_dir = Path(state_dir)
    master = _master_key(state_dir, create=False)
    key = _load_identity_key("audit", state_dir / _KEYS["audit"], master)
    if not isinstance(key, ed25519.Ed25519PrivateKey):
        raise RuntimeError("Unexpected desktop audit key format")
    return key


def get_tls_key_pem(state_dir: Path) -> bytes:
    state_dir = Path(state_dir)
    master = _master_key(state_dir, create=False)
    _load_identity_key("tls", state_dir / _KEYS["tls"], master)
    return _decrypt_private(state_dir / _KEYS["tls"], "tls", master)


def create_tls_runtime_file(state_dir: Path) -> Path:
    """Materialize a short-lived 0600 key file for Uvicorn's SSL loader."""
    pem = get_tls_key_pem(state_dir)
    fd, filename = tempfile.mkstemp(prefix="laptopwatch-tls-key-", suffix=".pem")
    path = Path(filename)
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(pem)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path


def get_evidence_key(state_dir: Path) -> bytes:
    """Derive a purpose-separated evidence key from the OS-protected master key."""
    master = _master_key(Path(state_dir), create=False)
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"LaptopWatch:desktop-evidence:chunked-aes-gcm:v1",
    ).derive(master)
