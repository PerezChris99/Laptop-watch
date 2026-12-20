"""Customer email identity, one-time enrollment and recovery tests."""
import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from fastapi.testclient import TestClient

from laptopwatch_billing.app import create_app, enc

NOW = 1_800_000_000
PRICE = "pri_" + "p" * 26


def public(key):
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def context(tmp_path, *, sender=None, clock=lambda: NOW):
    app = create_app(
        db_path=str(tmp_path / "identity.db"),
        webhook_secret="w" * 40, checkout_secret="c" * 40,
        operator_secret="o" * 40, signing_key=Ed25519PrivateKey.generate(),
        prices={PRICE: ("pro", 3)}, clock=clock, email_sender=sender)
    return app


def test_registration_requires_delivery_and_validates_address(tmp_path):
    app = context(tmp_path)
    with TestClient(app) as client:
        assert client.post("/v1/accounts/register", json={"email": "bad"}).status_code == 400
        assert client.post("/v1/accounts/register", json={"email": "person@example.com"}).status_code == 503
        assert app.state.store.db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 0


def test_verified_email_creates_one_time_invite_and_offline_recovery_code(tmp_path):
    sent = []
    app = context(tmp_path, sender=lambda *args: sent.append(args))
    with TestClient(app) as client:
        response = client.post("/v1/accounts/register", json={"email": "Owner@Example.com"})
        assert response.status_code == 200 and response.json()["accepted"] is True
        assert len(sent) == 1
        recipient, subject, body = sent[0]
        assert recipient == "owner@example.com"
        assert "verify" in subject.lower()
        token = body.splitlines()[2]
        assert len(token) == 43
        result = client.post("/v1/accounts/verify-email", json={"token": token})
        assert result.status_code == 200, result.text
        payload = result.json()
        account = payload["account_id"]
        invite = payload["invite_code"]
        recovery = payload["recovery_code"]
        assert len(recovery) == 43 and len(invite) == 43
        row = app.state.store.db.execute(
            "SELECT email,recovery_code_hash FROM customer_identities WHERE account_id=?",
            (account,)).fetchone()
        assert row["email"] == "owner@example.com"
        assert row["recovery_code_hash"] == hashlib.sha256(recovery.encode()).hexdigest()
        assert client.post("/v1/accounts/verify-email", json={"token": token}).status_code == 403

        key = Ed25519PrivateKey.generate()
        device = str(uuid.uuid4())
        timestamp, nonce = NOW, enc(secrets.token_bytes(16))
        pub = enc(public(key))
        digest = hashlib.sha256(invite.encode("ascii")).hexdigest()
        message = "\n".join([
            "LW-ENROLL-1", account, device, pub, str(timestamp), nonce, digest, "",
        ]).encode()
        enrollment = client.post("/v1/accounts/enroll", json={
            "account_id": account, "device_id": device, "public_key": pub,
            "invite_code": invite, "timestamp": timestamp, "nonce": nonce,
            "signature": enc(key.sign(message))})
        assert enrollment.status_code == 200, enrollment.text
        assert enrollment.json() == {"enrolled": True}
        assert client.post("/v1/accounts/enroll", json={
            "account_id": account, "device_id": device, "public_key": pub,
            "invite_code": invite, "timestamp": timestamp, "nonce": nonce,
            "signature": enc(key.sign(message))}).status_code == 403


def test_registration_email_is_not_enumerable_and_mail_rate_is_bounded(tmp_path):
    sent = []
    app = context(tmp_path, sender=lambda *args: sent.append(args))
    with TestClient(app) as client:
        for _ in range(4):
            result = client.post("/v1/accounts/register", json={"email": "owner@example.com"})
            assert result.status_code == 200
            assert result.json()["accepted"] is True
        assert len(sent) == 3


def test_failed_email_delivery_discards_unusable_challenge(tmp_path):
    def fail(*_args):
        raise OSError("smtp unavailable")
    app = context(tmp_path, sender=fail)
    with TestClient(app) as client:
        assert client.post("/v1/accounts/register", json={"email": "owner@example.com"}).status_code == 503
        assert app.state.store.db.execute("SELECT COUNT(*) FROM account_email_challenges").fetchone()[0] == 0


def test_recovery_requires_email_token_recovery_code_and_new_device_signature(tmp_path):
    sent = []
    app = context(tmp_path, sender=lambda *args: sent.append(args))
    with TestClient(app) as client:
        client.post("/v1/accounts/register", json={"email": "owner@example.com"})
        registration_token = sent[-1][2].splitlines()[2]
        created = client.post("/v1/accounts/verify-email", json={"token": registration_token}).json()
        account, old_invite, recovery = created["account_id"], created["invite_code"], created["recovery_code"]

        old_key, new_key = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        old_device, new_device = str(uuid.uuid4()), str(uuid.uuid4())
        def enroll(device, key, invite):
            timestamp, nonce, pub = NOW, enc(secrets.token_bytes(16)), enc(public(key))
            digest = hashlib.sha256(invite.encode("ascii")).hexdigest()
            message = (
                f"LW-ENROLL-1\n{account}\n{device}\n{pub}\n"
                f"{timestamp}\n{nonce}\n{digest}\n"
            ).encode()
            return client.post("/v1/accounts/enroll", json={
                "account_id": account, "device_id": device, "public_key": pub,
                "invite_code": invite, "timestamp": timestamp, "nonce": nonce,
                "signature": enc(key.sign(message))})
        assert enroll(old_device, old_key, old_invite).status_code == 200

        assert client.post("/v1/accounts/recover", json={"email": "owner@example.com"}).json()["accepted"]
        assert "Account ID: " + account in sent[-1][2]
        recovery_token = sent[-1][2].splitlines()[4]
        nonce, timestamp, pub = enc(secrets.token_bytes(16)), NOW, enc(public(new_key))
        email_digest = hashlib.sha256(recovery_token.encode("ascii")).hexdigest()
        recovery_digest = hashlib.sha256(recovery.encode("ascii")).hexdigest()
        challenge = "\n".join([
            "LW-RECOVER-1", account, new_device, pub, str(timestamp), nonce,
            email_digest, recovery_digest, "",
        ]).encode()
        body = {
            "account_id": account, "device_id": new_device, "public_key": pub,
            "email_token": recovery_token, "recovery_code": recovery,
            "timestamp": timestamp, "nonce": nonce, "signature": enc(new_key.sign(challenge))}
        response = client.post("/v1/accounts/complete-recovery", json=body)
        assert response.status_code == 200, response.text
        rotated = response.json()["recovery_code"]
        assert response.json()["revoked_previous_devices"] is True
        assert rotated != recovery
        assert app.state.store.db.execute("SELECT COUNT(*) FROM devices WHERE account_id=?",
                                         (account,)).fetchone()[0] == 1
        assert app.state.store.device_public_key(account, new_device) == public(new_key)
        assert client.post("/v1/accounts/complete-recovery", json=body).status_code == 403
        assert client.post("/v1/accounts/recover", json={"email": "unknown@example.com"}).json()["accepted"]


def test_recovery_bad_code_counts_toward_five_attempt_limit(tmp_path):
    sent = []
    app = context(tmp_path, sender=lambda *args: sent.append(args))
    with TestClient(app) as client:
        client.post("/v1/accounts/register", json={"email": "owner@example.com"})
        reg = sent[-1][2].splitlines()[2]
        created = client.post("/v1/accounts/verify-email", json={"token": reg}).json()
        account, correct_code = created["account_id"], created["recovery_code"]
        client.post("/v1/accounts/recover", json={"email": "owner@example.com"})
        token = sent[-1][2].splitlines()[4]
        assert "Account ID: " + account in sent[-1][2]
        key = Ed25519PrivateKey.generate()
        device = str(uuid.uuid4())
        for _ in range(5):
            nonce, pub, timestamp = enc(secrets.token_bytes(16)), enc(public(key)), NOW
            bad_code = enc(secrets.token_bytes(32))
            email_digest = hashlib.sha256(token.encode()).hexdigest()
            recovery_digest = hashlib.sha256(bad_code.encode()).hexdigest()
            msg = "\n".join([
                "LW-RECOVER-1", account, device, pub, str(timestamp), nonce,
                email_digest, recovery_digest, "",
            ]).encode()
            result = client.post("/v1/accounts/complete-recovery", json={
                "account_id": account, "device_id": device, "public_key": pub,
                "email_token": token, "recovery_code": bad_code,
                "timestamp": timestamp, "nonce": nonce, "signature": enc(key.sign(msg))})
            assert result.status_code == 403
        row = app.state.store.db.execute(
            "SELECT attempts FROM account_email_challenges WHERE token_hash=?",
            (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        assert row["attempts"] == 5



def test_successful_verification_invalidates_parallel_registration_links(tmp_path):
    sent = []
    app = context(tmp_path, sender=lambda *args: sent.append(args))
    with TestClient(app) as client:
        for _ in range(2):
            result = client.post("/v1/accounts/register", json={"email": "owner@example.com"})
            assert result.status_code == 200
        first = sent[0][2].splitlines()[2]
        second = sent[1][2].splitlines()[2]
        assert first != second
        assert client.post("/v1/accounts/verify-email", json={"token": first}).status_code == 200
        assert client.post("/v1/accounts/verify-email", json={"token": second}).status_code == 403
        remaining = app.state.store.db.execute(
            "SELECT COUNT(*) FROM account_email_challenges "
            "WHERE email='owner@example.com' AND purpose='verify_email' AND consumed_at IS NULL"
        ).fetchone()[0]
        assert remaining == 0
