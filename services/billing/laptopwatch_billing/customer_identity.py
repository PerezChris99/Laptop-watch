"""Customer email verification and high-entropy account recovery.

The service stores only hashes of one-time email tokens and recovery codes.
Device recovery requires both verified-mail access and the offline recovery
code, plus proof of possession of the replacement device's Ed25519 key.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

_B64 = re.compile(r"^[A-Za-z0-9_-]+$")


def enc(data: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def dec(value: str, size: int | None = None) -> bytes:
    import base64
    if not isinstance(value, str) or not _B64.fullmatch(value) or len(value) > 2048:
        raise ValueError("invalid base64url")
    raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if enc(raw) != value or (size is not None and len(raw) != size):
        raise ValueError("invalid base64url length")
    return raw


def strict_uuid(value: str) -> str:
    return str(uuid.UUID(str(value)))


_EMAIL = re.compile(r"^[^\s@<>]{1,64}@[^\s@<>]{1,189}\.[^\s@<>]{2,63}$")


def normalize_email(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("invalid email address")
    value = value.strip().casefold()
    if len(value) > 254 or not _EMAIL.fullmatch(value):
        raise ValueError("invalid email address")
    return value


def _token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


class CustomerIdentityStore:
    """Identity records layered on the billing service's transactional SQLite store."""

    def __init__(self, store):
        self.store = store
        with store.tx() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS customer_identities(
                account_id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                recovery_code_hash TEXT NOT NULL,
                verified_at INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                FOREIGN KEY(account_id) REFERENCES accounts(id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS account_email_challenges(
                token_hash TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                account_id TEXT,
                purpose TEXT NOT NULL CHECK(purpose IN ('verify_email','recover_account')),
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                consumed_at INTEGER,
                attempts INTEGER NOT NULL DEFAULT 0)""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_email_challenges_rate
                ON account_email_challenges(email,purpose,created_at)""")

    @staticmethod
    def _new_token() -> str:
        return enc(secrets.token_bytes(32))

    def begin_challenge(self, email: str, purpose: str, now: int) -> str | None:
        email = normalize_email(email)
        if purpose not in {"verify_email", "recover_account"}:
            raise ValueError("unsupported identity challenge")
        token = self._new_token()
        digest = _token_hash(token)
        with self.store.tx() as db:
            db.execute("DELETE FROM account_email_challenges WHERE expires_at <= ? OR consumed_at IS NOT NULL",
                       (now - 86400,))
            identity = db.execute(
                "SELECT account_id FROM customer_identities WHERE email=?", (email,)
            ).fetchone()
            if (purpose == "verify_email" and identity) or (purpose == "recover_account" and not identity):
                return None
            account_id = identity["account_id"] if identity else None
            # Bound mail volume per address independently of the IP rate limiter.
            count = db.execute("""SELECT COUNT(*) FROM account_email_challenges
                WHERE email=? AND purpose=? AND created_at>? AND consumed_at IS NULL""",
                (email, purpose, now - 3600)).fetchone()[0]
            if count >= 3:
                return None
            db.execute("""INSERT INTO account_email_challenges
                (token_hash,email,account_id,purpose,created_at,expires_at)
                VALUES (?,?,?,?,?,?)""",
                (digest, email, account_id, purpose, now, now + 900))
        return token

    def challenge_account_id(self, token: str, now: int) -> str | None:
        try:
            digest = _token_hash(token)
        except (AttributeError, UnicodeEncodeError):
            return None
        with self.store.lock:
            row = self.store.db.execute("""SELECT account_id FROM account_email_challenges
                WHERE token_hash=? AND purpose='recover_account' AND consumed_at IS NULL
                AND expires_at>? AND attempts<5""", (digest, now)).fetchone()
        return row["account_id"] if row else None

    def discard_challenge(self, token: str) -> None:
        try:
            digest = _token_hash(token)
        except (AttributeError, UnicodeEncodeError):
            return
        with self.store.tx() as db:
            db.execute("DELETE FROM account_email_challenges WHERE token_hash=?", (digest,))

    def verify_email(self, token: str, now: int) -> dict:
        try:
            digest = _token_hash(token)
        except (AttributeError, UnicodeEncodeError) as exc:
            raise ValueError("invalid verification token") from exc
        recovery_code = self._new_token()
        invite_code = self._new_token()
        account_id = str(uuid.uuid4())
        with self.store.tx() as db:
            challenge = db.execute("""SELECT * FROM account_email_challenges
                WHERE token_hash=? AND purpose='verify_email' AND consumed_at IS NULL
                AND expires_at>? AND attempts<5""", (digest, now)).fetchone()
            if challenge is None:
                raise ValueError("verification token is invalid or expired")
            if db.execute("SELECT 1 FROM customer_identities WHERE email=?",
                          (challenge["email"],)).fetchone():
                db.execute("UPDATE account_email_challenges SET consumed_at=? WHERE token_hash=?",
                           (now, digest))
                raise ValueError("email already registered")
            db.execute("INSERT INTO accounts(id) VALUES (?)", (account_id,))
            db.execute("""INSERT INTO customer_identities
                (account_id,email,recovery_code_hash,verified_at,created_at)
                VALUES (?,?,?,?,?)""",
                (account_id, challenge["email"], _token_hash(recovery_code), now, now))
            db.execute("""INSERT INTO enrollment_invites(token_hash,account_id,expires_at)
                VALUES (?,?,?)""",
                (_token_hash(invite_code), account_id, now + 900))
            # Any parallel registration links for this address are invalidated
            # by the first successful activation.
            db.execute("""UPDATE account_email_challenges SET consumed_at=?
                WHERE email=? AND purpose='verify_email' AND consumed_at IS NULL""",
                (now, challenge["email"]))
        return {"account_id": account_id, "invite_code": invite_code,
                "recovery_code": recovery_code, "invite_expires_in_seconds": 900}

    def complete_recovery(self, *, account_id: str, device_id: str, public_key: bytes,
                          email_token: str, recovery_code: str, timestamp: int,
                          nonce: str, signature: bytes, now: int) -> str:
        account_id, device_id = strict_uuid(account_id), strict_uuid(device_id)
        if isinstance(timestamp, bool) or not isinstance(timestamp, int) or abs(now - timestamp) > 60:
            raise ValueError("stale recovery proof")
        if not isinstance(recovery_code, str) or len(recovery_code) > 128:
            raise ValueError("invalid recovery code")
        dec(email_token, 32)
        dec(recovery_code, 32)
        token_digest = _token_hash(email_token)
        recovery_digest = _token_hash(recovery_code)
        dec(nonce, 16)
        if not isinstance(public_key, bytes) or len(public_key) != 32:
            raise ValueError("invalid recovery public key")
        if not isinstance(signature, bytes) or len(signature) != 64:
            raise ValueError("invalid recovery signature")
        Ed25519PublicKey.from_public_bytes(public_key)
        recovery_message = (
            f"LW-RECOVER-1\n{account_id}\n{device_id}\n{enc(public_key)}\n"
            f"{timestamp}\n{nonce}\n{token_digest}\n{recovery_digest}\n"
        ).encode("ascii")
        replacement_code = self._new_token()
        rejected = False
        with self.store.tx() as db:
            challenge = db.execute("""SELECT * FROM account_email_challenges
                WHERE token_hash=? AND account_id=? AND purpose='recover_account'
                AND consumed_at IS NULL AND expires_at>? AND attempts<5""",
                (token_digest, account_id, now)).fetchone()
            identity = db.execute("""SELECT recovery_code_hash FROM customer_identities
                WHERE account_id=?""", (account_id,)).fetchone()
            closed = db.execute("SELECT 1 FROM closed_accounts WHERE account_id=?",
                                (account_id,)).fetchone()
            if challenge is None or identity is None or closed:
                rejected = True
            elif not hmac.compare_digest(identity["recovery_code_hash"], recovery_digest):
                db.execute("UPDATE account_email_challenges SET attempts=attempts+1 WHERE token_hash=?",
                           (token_digest,))
                rejected = True
            else:
                try:
                    Ed25519PublicKey.from_public_bytes(public_key).verify(signature, recovery_message)
                except Exception:
                    db.execute("UPDATE account_email_challenges SET attempts=attempts+1 WHERE token_hash=?",
                               (token_digest,))
                    rejected = True
            if not rejected:
                # Recovery is an explicit identity reset: revoke every old phone key,
                # replay nonce and outstanding invitation before registering the new key.
                db.execute("DELETE FROM lease_nonces WHERE device_id IN "
                           "(SELECT id FROM devices WHERE account_id=?)", (account_id,))
                db.execute("DELETE FROM devices WHERE account_id=?", (account_id,))
                db.execute("DELETE FROM enrollment_invites WHERE account_id=?", (account_id,))
                db.execute("INSERT INTO devices(id,account_id,public_key) VALUES (?,?,?)",
                           (device_id, account_id, public_key))
                db.execute("UPDATE customer_identities SET recovery_code_hash=? WHERE account_id=?",
                           (_token_hash(replacement_code), account_id))
                db.execute("UPDATE account_email_challenges SET consumed_at=? WHERE token_hash=?",
                           (now, token_digest))
        if rejected:
            raise ValueError("account recovery rejected")
        return replacement_code
