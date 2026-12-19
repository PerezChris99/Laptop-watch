from pathlib import Path
import os
import tempfile
import time
import uuid

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
import pytest

from laptopwatch.audit import SignedAuditLog
from laptopwatch.gateway import create_app, GatewayState
from laptopwatch.security import PairingRegistry, SignedRequestVerifier, SlidingWindowLimiter, b64url, sign_request


class FakeController:
    def __init__(self):
        self.locks = 0
        self.alarms = 0
        self.snapshots = 0
    def lock(self):
        self.locks += 1
        return True
    def alarm(self):
        self.alarms += 1
        return True
    def snapshot(self):
        self.snapshots += 1
        return b'\xff\xd8\xff\xd9'


@pytest.fixture
def gateway(tmp_path):
    identity = str(uuid.uuid4())
    key = Ed25519PrivateKey.generate()
    register = PairingRegistry(tmp_path / 'paired.db')
    register.pair(identity, key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw), locally_approved=True)
    ctrl = FakeController()
    audit = SignedAuditLog(tmp_path / 'audit.log', Ed25519PrivateKey.generate())
    state = GatewayState(SignedRequestVerifier(register, SlidingWindowLimiter(max_attempts=100)), audit, ctrl)
    client = TestClient(create_app(state), base_url='https://localhost')
    yield client, identity, key, ctrl, register, state
    client.close()
    register.close()


def signed(client, identity, key, method, path, body=b'', nonce=None, url=None):
    nonce = b64url(uuid.uuid4().bytes) if nonce is None else nonce
    headers = sign_request(key, device_id=identity, method=method, path=path, body=body,
                           timestamp=int(time.time()), nonce=nonce)
    return client.request(method, url or path, content=body, headers=headers)


def test_requires_authenticated_signature(gateway):
    client, identity, key, ctrl, reg, state = gateway
    r = client.post('/api/lock')
    assert r.status_code == 401
    assert ctrl.locks == 0


def test_signed_lock_and_alarm_with_audit(gateway):
    client, identity, key, ctrl, reg, state = gateway
    assert signed(client, identity, key, 'POST', '/api/lock').json() == {'success': True}
    assert signed(client, identity, key, 'POST', '/api/alarm').status_code == 200
    assert ctrl.locks == ctrl.alarms == 1
    records = (Path(state.audit.path)).read_text().splitlines()
    assert len(records) == 2


def test_camera_fails_closed_when_disarmed(gateway):
    client, identity, key, ctrl, reg, state = gateway
    r = signed(client, identity, key, 'GET', '/api/camera/frame')
    assert r.status_code == 409
    assert ctrl.snapshots == 0
    assert signed(client, identity, key, 'POST', '/api/config/armed', b'{"armed":true}').status_code == 200
    r = signed(client, identity, key, 'GET', '/api/camera/frame')
    assert r.status_code == 200
    assert r.headers['content-type'] == 'image/jpeg'
    assert ctrl.snapshots == 1


def test_gateway_blocks_query_token_even_with_valid_signature(gateway):
    client, identity, key, ctrl, reg, state = gateway
    r = signed(client, identity, key, 'POST', '/api/lock', url='/api/lock?pin=7890')
    assert r.status_code == 400
    assert ctrl.locks == 0


def test_gateway_replay_does_not_act_twice(gateway):
    client, identity, key, ctrl, reg, state = gateway
    nonce = b64url(uuid.uuid4().bytes)
    assert signed(client, identity, key, 'POST', '/api/lock', nonce=nonce).status_code == 200
    assert signed(client, identity, key, 'POST', '/api/lock', nonce=nonce).status_code == 401
    assert ctrl.locks == 1


def test_gateway_rejects_revoked_device(gateway):
    client, identity, key, ctrl, reg, state = gateway
    reg.revoke(identity)
    assert signed(client, identity, key, 'POST', '/api/lock').status_code == 401
    assert ctrl.locks == 0


def test_oversize_body_denied(gateway):
    client, identity, key, ctrl, reg, state = gateway
    assert client.post('/api/lock', content=b'x' * (65536 + 1)).status_code == 413
    assert ctrl.locks == 0


def test_unsigned_remote_http_denied(tmp_path):
    from fastapi.testclient import TestClient
    from laptopwatch.gateway import create_app
    from laptopwatch.security import PairingRegistry, SignedRequestVerifier
    class Dummy: pass
    registry = PairingRegistry(tmp_path / 'auth.db')
    app = create_app(GatewayState(SignedRequestVerifier(registry),
                                  SignedAuditLog(tmp_path / 'log', Ed25519PrivateKey.generate()), Dummy()))
    client = TestClient(app, base_url='http://remote-host')
    assert client.get('/api/status').status_code == 403
    client.close()
    registry.close()


def test_invalid_arm_payload_rejected(gateway):
    client, identity, key, ctrl, reg, state = gateway
    assert signed(client, identity, key, 'POST', '/api/config/armed', b'{"armed":"true"}').status_code == 400
    assert not state.get_armed()


def test_signed_photo_mp4_download_and_disarm(gateway, tmp_path):
    """Gateway is safe by default; a paired identity may capture only after arming."""
    from laptopwatch.evidence import CaptureUnavailable, VideoResult

    client, identity, key, ctrl, reg, state = gateway

    class FakeEvidence:
        max_duration_seconds = 180.0

        def __init__(self):
            self.directory = tmp_path
            self.recording = False
            self.media = {}

        def snapshot(self):
            return b'\xff\xd8\xff\xd9'

        def take_photo(self):
            evidence_id = 'a' * 32
            filename = f'photo-{evidence_id}.jpg.lwenc'
            self.media[('photo', evidence_id)] = self.snapshot()
            return {'id': evidence_id, 'kind': 'photo', 'filename': filename, 'size_bytes': 64}

        def start_recording(self):
            self.recording = True
            return 'b' * 32

        def stop_recording(self):
            assert self.recording
            self.recording = False
            evidence_id = 'b' * 32
            filename = f'video-{evidence_id}.mp4.lwenc'
            self.media[('video', evidence_id)] = b'test-video'
            return VideoResult(evidence_id, 3, 64, filename)

        def materialize_decrypted(self, kind, evidence_id):
            data = self.media.get((kind, evidence_id))
            if data is None:
                raise CaptureUnavailable('Evidence not found')
            fd, name = tempfile.mkstemp(suffix='.jpg' if kind == 'photo' else '.mp4')
            path = Path(name)
            with os.fdopen(fd, 'wb') as output:
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
            return path

        def stop_if_recording(self):
            self.recording = False

    fake = FakeEvidence()
    state.evidence = fake
    assert signed(client, identity, key, 'POST', '/api/camera/photo').status_code == 409
    assert signed(client, identity, key, 'POST', '/api/camera/record/start').status_code == 409
    assert signed(client, identity, key, 'POST', '/api/config/armed', b'{"armed":true}').status_code == 200
    photo = signed(client, identity, key, 'POST', '/api/camera/photo')
    assert photo.status_code == 200
    assert photo.json()['kind'] == 'photo'
    img = signed(client, identity, key, 'GET', '/api/evidence/photo/' + 'a' * 32)
    assert img.status_code == 200
    assert img.content == b'\xff\xd8\xff\xd9'
    assert signed(client, identity, key, 'POST', '/api/camera/record/start').status_code == 200
    clip = signed(client, identity, key, 'POST', '/api/camera/record/stop')
    assert clip.status_code == 200
    assert clip.json()['frames'] == 3
    mp4 = signed(client, identity, key, 'GET', '/api/evidence/video/' + 'b' * 32)
    assert mp4.status_code == 200 and mp4.content == b'test-video'
    SignedAuditLog.verify(state.audit.path, state.audit.private_key.public_key())
    audit_events = [__import__('json').loads(line)['event']
                    for line in Path(state.audit.path).read_text().splitlines()]
    downloads = [event['metadata'] for event in audit_events
                 if event['action'] == 'evidence_access' and
                 event['metadata'].get('operation') == 'download_authorized']
    assert downloads == [
        {'operation': 'download_authorized', 'evidence_id': 'a' * 32, 'kind': 'photo'},
        {'operation': 'download_authorized', 'evidence_id': 'b' * 32, 'kind': 'video'},
    ]
    assert signed(client, identity, key, 'POST', '/api/config/armed', b'{"armed":false}').status_code == 200
    assert signed(client, identity, key, 'POST', '/api/camera/photo').status_code == 409



def test_location_returns_only_a_stored_real_fix(gateway, tmp_path):
    from laptopwatch.tracking import LocationFix, LastSeenStore, TrackingService
    client, identity, key, ctrl, reg, state = gateway
    assert signed(client, identity, key, 'GET', '/api/location/last-seen').status_code == 503

    now_ms = int(time.time() * 1000)
    store = LastSeenStore(tmp_path / 'lastseen.db')
    try:
        state.tracking = TrackingService(store, receiver=None)
        assert signed(client, identity, key, 'GET', '/api/location/last-seen').status_code == 404
        store.add(LocationFix(0.3476, 32.5825, 17.5, now_ms), now_ms=now_ms)
        response = signed(client, identity, key, 'GET', '/api/location/last-seen')
        assert response.status_code == 200
        assert response.json()['accuracy_meters'] == 17.5
        assert response.json()['provider'] == 'gpsd-gnss'
    finally:
        store.close()

def test_evidence_inventory_requires_auth_and_returns_real_metadata(gateway, tmp_path):
    from laptopwatch.evidence import EvidenceRecorder
    client, identity, key, ctrl, registry, state = gateway
    assert client.get('/api/evidence/list').status_code == 401
    state.evidence = EvidenceRecorder(tmp_path)
    photo = state.evidence.store_photo(b'\\xff\\xd8valid\\xff\\xd9')
    response = signed(client, identity, key, 'GET', '/api/evidence/list')
    assert response.status_code == 200
    assert response.json()['limit'] == 100
    items = response.json()['items']
    assert len(items) == 1
    assert items[0]['kind'] == 'photo'
    assert items[0]['id'] == photo['id']
    assert items[0]['size_bytes'] == photo['size_bytes']
    SignedAuditLog.verify(state.audit.path, state.audit.private_key.public_key())
    audit_rows = [__import__('json').loads(line)['event']
                  for line in Path(state.audit.path).read_text().splitlines()]
    access = [row for row in audit_rows if row['action'] == 'evidence_access']
    assert access[-1]['metadata'] == {'operation': 'list', 'item_count': '1'}
    registry.revoke(identity)
    assert signed(client, identity, key, 'GET', '/api/evidence/list').status_code == 401



def test_signed_gnss_history_requires_approved_device_and_real_store(gateway, tmp_path):
    from types import SimpleNamespace
    from laptopwatch.tracking import LastSeenStore, LocationFix

    client, identity, key, ctrl, registry, state = gateway
    assert client.get('/api/location/history').status_code == 401
    assert signed(client, identity, key, 'GET', '/api/location/history').status_code == 503

    store = LastSeenStore(tmp_path / 'gnss-history.db')
    try:
        now = int(time.time() * 1000)
        store.add(LocationFix(latitude=0.2, longitude=32.5, accuracy_m=8.0,
                              observed_at_ms=now, provider='gpsd-gnss'), now_ms=now)
        state.tracking = SimpleNamespace(store=store)
        response = signed(client, identity, key, 'GET', '/api/location/history')
        assert response.status_code == 200
        data = response.json()
        assert data['is_live_fix'] is False
        assert len(data['fixes']) == 1
        assert data['fixes'][0]['is_live_fix'] is False
        assert data['fixes'][0]['provider'] == 'gpsd-gnss'
        registry.revoke(identity)
        assert signed(client, identity, key, 'GET', '/api/location/history').status_code == 401
    finally:
        store.close()
