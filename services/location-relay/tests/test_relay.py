"""Isolated local integration tests for owner-provisioned relay auth and receipt."""
import secrets
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from laptopwatch.security import PairingRegistry, SignedRequestVerifier, sign_request, b64url
from laptopwatch_relay.app import create_relay, RelayStore, VerifiedFix
from hashlib import sha256


@pytest.fixture
def relay(tmp_path):
    registry=PairingRegistry(tmp_path/"keys.db")
    storage=RelayStore(tmp_path/"locations.db")
    desktop_key=Ed25519PrivateKey.generate()
    phone_key=Ed25519PrivateKey.generate()
    desktop_id=str(uuid.uuid4())
    phone_id=str(uuid.uuid4())
    for identity,key,role in (
        (desktop_id,desktop_key,"desktop"),
        (phone_id,phone_key,"owner_phone"),
    ):
        storage.enroll(registry,identity,
            key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw),
            role)
    client=TestClient(create_relay(registry,storage),base_url="http://localhost")
    yield client, (desktop_id,desktop_key), (phone_id,phone_key), storage, registry
    client.close()
    storage.close()
    registry.close()


def signed(client, device, method, path, payload=b""):
    identity,key=device
    headers=sign_request(key,method=method,path=path,body=payload,
        timestamp=int(time.time()),nonce=b64url(secrets.token_bytes(16)),
        device_id=identity)
    return client.request(method,path,content=payload,headers=headers)


def fix(event_id=1,lat=0.3476,when=None):
    import json
    return json.dumps({
        "event_id":event_id, "latitude":float(lat), "longitude":32.5825,
        "accuracy_meters":15.5, "observed_at_ms":int(time.time()*1000) if when is None else when,
        "provider":"gpsd-gnss"
    },separators=(",",":"),sort_keys=True).encode()


def test_only_owner_enrolled_desktop_can_report(relay):
    client,desktop,phone,storage,registry=relay
    payload=fix()
    assert client.post("/api/location/report",content=payload).status_code==401
    assert signed(client,phone,"POST","/api/location/report",payload).status_code==403
    assert signed(client,desktop,"POST","/api/location/report",payload).status_code==200


def test_authenticated_receipt_and_private_last_seen(relay):
    client,desktop,phone,storage,registry=relay
    from hashlib import sha256
    payload=fix(event_id=2)
    receipt=signed(client,desktop,"POST","/api/location/report",payload)
    assert receipt.status_code==200
    assert receipt.json()["event_id"]==2
    assert receipt.json()["sha256"]==sha256(payload).hexdigest()
    assert signed(client,desktop,"GET","/api/location/latest").status_code==403
    last=signed(client,phone,"GET","/api/location/latest")
    assert last.status_code==200
    data=last.json()
    assert data["latitude"]==0.3476
    assert data["accuracy_meters"]==15.5
    assert data["is_live_fix"] is False
    assert data["received_at_ms"]>=data["observed_at_ms"]-1000


def test_offline_redelivery_is_idempotent_but_changed_event_fails(relay):
    client,desktop,phone,store,registry=relay
    payload=fix(event_id=3)
    first=signed(client,desktop,"POST","/api/location/report",payload)
    assert first.status_code==200
    second=signed(client,desktop,"POST","/api/location/report",payload)
    assert second.status_code==200
    assert first.json()["sha256"]==second.json()["sha256"]
    conflicting=fix(event_id=3,lat=0.2)
    assert signed(client,desktop,"POST","/api/location/report",conflicting).status_code==422


def test_replay_request_rejected_and_key_revocation(relay):
    client,desktop,phone,store,registry=relay
    identity,key=desktop
    payload=fix(5)
    headers=sign_request(key,method="POST",path="/api/location/report",
        body=payload,timestamp=int(time.time()),nonce=b64url(secrets.token_bytes(16)),
        device_id=identity)
    assert client.post("/api/location/report",data=payload,headers=headers).status_code==200
    assert client.post("/api/location/report",data=payload,headers=headers).status_code==401
    registry.revoke(identity)
    assert signed(client,desktop,"POST","/api/location/report",fix(6)).status_code==401


def test_owner_delete_only(relay):
    client,desktop,phone,store,registry=relay
    assert signed(client,desktop,"POST","/api/location/report",fix()).status_code==200
    assert signed(client,desktop,"POST","/api/location/clear").status_code==403
    assert signed(client,phone,"POST","/api/location/clear").status_code==200
    assert signed(client,phone,"GET","/api/location/latest").status_code==404


def test_fabricated_or_future_data_rejected(relay):
    client,desktop,phone,store,registry=relay
    assert signed(client,desktop,"POST","/api/location/report",
        fix(lat=92)).status_code==422
    assert signed(client,desktop,"POST","/api/location/report",
        fix(7,when=int(time.time()*1000)+3600_000)).status_code==422


def test_last_seen_is_encrypted_at_rest_across_restarts(tmp_path):
    from laptopwatch_relay.app import RelayStore, VerifiedFix
    db=tmp_path/"encrypted-locations.sqlite"
    store=RelayStore(db)
    desktop=str(uuid.uuid4())
    fix=VerifiedFix(
        event_id=21, latitude=0.347617, longitude=32.582520,
        accuracy_meters=7.5, observed_at_ms=int(time.time()*1000),
        provider="gpsd-gnss"
    )
    assert store.accept(desktop,fix,"a"*64)
    assert store.latest()["latitude"]==0.347617
    store.close()
    import sqlite3
    conn=sqlite3.connect(db)
    row=conn.execute("SELECT encrypted FROM location_reports WHERE event_id=21").fetchone()[0]
    assert b"0.347617" not in row
    assert b"32.58252" not in row
    conn.close()
    opened=RelayStore(db)
    assert opened.latest()["accuracy_meters"]==7.5
    opened.close()
    keyfile=db.with_suffix(".location-key")
    keyfile.write_bytes(b"0"*32)
    broken=RelayStore(db)
    with pytest.raises(RuntimeError,match="authentication"):
        broken.latest()
    broken.close()


def test_rejects_preexisting_plaintext_schema(tmp_path):
    import sqlite3
    db=tmp_path/"old.sqlite"
    conn=sqlite3.connect(db)
    conn.execute("CREATE TABLE location_reports(latitude REAL NOT NULL)")
    conn.close()
    with pytest.raises(RuntimeError,match="plaintext"):
        RelayStore(db)



def test_location_retention_purges_expired_encrypted_history(tmp_path):
    db = tmp_path / "location-retention.sqlite"
    store = RelayStore(db, retention_days=2)
    data = fix(event_id=71)
    verified = VerifiedFix.model_validate_json(data)
    assert store.accept(str(uuid.uuid4()), verified, sha256(data).hexdigest()) is True
    assert store.latest() is not None

    now = int(time.time() * 1000)
    store.db.execute(
        "UPDATE location_reports SET received_at_ms=?",
        (now - 3 * 86_400_000,),
    )
    assert store.purge_expired(now_ms=now) == 1
    assert store.latest() is None
    assert store.db.execute("SELECT COUNT(*) FROM location_reports").fetchone()[0] == 0
    store.close()


@pytest.mark.parametrize("value", [0, -1, 366, True, 2.5, "30"])
def test_location_retention_rejects_unsafe_configuration(tmp_path, value):
    with pytest.raises(ValueError, match="between 1 and 365"):
        RelayStore(tmp_path / f"invalid-location-retention-{value}.sqlite", retention_days=value)
