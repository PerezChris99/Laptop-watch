from datetime import datetime, timezone
import json
import math
import sqlite3
import time
import pytest
from laptopwatch.tracking import LocationFix, LastSeenStore, GpsdReceiver, TrackingService

NOW = int(time.time() * 1000)


def good_fix(offset_ms=0):
    return LocationFix(0.3497, 32.6097, 8.5, NOW + offset_ms)


def test_rejects_impossible_or_fabricated_accuracy(tmp_path):
    store = LastSeenStore(tmp_path/'pos.db')
    for fix in [LocationFix(91, 1, 5, NOW), LocationFix(1, 181, 5, NOW),
                LocationFix(1, 2, 0, NOW), LocationFix(float('nan'), 2, 5, NOW),
                LocationFix(1, 2, 5, NOW-350000), LocationFix(1, 2, 5, NOW, 'fake')]:
        with pytest.raises(ValueError):
            store.add(fix, now_ms=NOW)
    assert store.latest(now_ms=NOW) is None
    store.close()


def test_last_seen_persists_across_restarts_and_expires(tmp_path):
    path = tmp_path/'track.db'
    s = LastSeenStore(path)
    idx = s.add(good_fix(), now_ms=NOW)
    assert idx > 0
    assert not s.latest(now_ms=NOW)['is_live_fix']
    assert s.latest(now_ms=NOW)['is_recent_fix']
    s.close()
    s = LastSeenStore(path)
    l = s.latest(now_ms=NOW+3600_000)
    assert l['is_live_fix'] is False
    assert l['age_ms'] == 3600_000
    assert l['latitude'] == 0.3497
    s.close()


def test_offline_queue_ack_only_on_remote_receipt(tmp_path):
    s = LastSeenStore(tmp_path/'track.db')
    s.add(good_fix(), now_ms=NOW)
    svc = TrackingService(s, receiver=None)
    assert svc.on_secure_transport_available(lambda eid, fix: False) == 0
    assert len(s.pending()) == 1
    calls=[]
    assert svc.on_secure_transport_available(lambda eid, fix: calls.append(eid) or True) == 1
    assert len(s.pending()) == 0
    assert calls
    s.close()


def test_reconnect_exception_keeps_fix_queued(tmp_path):
    s = LastSeenStore(tmp_path/'track.db')
    s.add(good_fix(), now_ms=NOW)
    def failure(eid, fix):
        raise ConnectionError('still offline')
    assert TrackingService(s, None).on_secure_transport_available(failure) == 0
    assert len(s.pending()) == 1
    s.close()


def test_valid_gpsd_fix_never_fabricates_precision():
    time_iso=datetime.fromtimestamp(NOW/1000, timezone.utc).isoformat()
    obj={'class':'TPV','mode':3,'lat':0.3497,'lon':32.6097,'epx':15,'epy':20,'time':time_iso}
    result=GpsdReceiver.parse_tpv(obj,now_ms=NOW)
    assert result.accuracy_m == 25.0
    assert result.provider == 'gpsd-gnss'
    assert GpsdReceiver.parse_tpv({**obj, 'epx':None},now_ms=NOW) is None
    assert GpsdReceiver.parse_tpv({**obj, 'time': '2020-01-01T00:00:00Z'},now_ms=NOW) is None
    assert GpsdReceiver.parse_tpv({**obj, 'mode':1},now_ms=NOW) is None


def test_gpsd_rejects_remote_source():
    with pytest.raises(ValueError):
        GpsdReceiver('8.8.8.8')


def test_refresh_uses_receiver_and_queues(tmp_path):
    class Receiver:
        def read_fix(self, *, now_ms=None): return good_fix()
    s=LastSeenStore(tmp_path/'track.db')
    service=TrackingService(s,Receiver())
    assert service.refresh(now_ms=NOW)['is_live_fix']
    assert len(s.pending()) == 1
    s.close()


def test_opt_in_location_poller_samples_and_stops(tmp_path):
    import threading
    from laptopwatch.tracking import LocationPoller
    class Receiver:
        def __init__(self): self.calls=0; self.first=threading.Event()
        def read_fix(self, *, now_ms=None):
            self.calls += 1
            self.first.set()
            return None
    r=Receiver()
    s=LastSeenStore(tmp_path/'pos.db')
    poller=LocationPoller(TrackingService(s,r),interval_seconds=1.0)
    poller.start()
    assert r.first.wait(timeout=1)
    poller.stop()
    assert r.calls>=1
    assert s.latest() is None
    s.close()



def test_local_location_retention_purges_expired_rows_and_pending_queue(tmp_path):
    store = LastSeenStore(tmp_path / "retention.db", retention_days=2)
    old = NOW - 3 * 86_400_000
    store.add(LocationFix(0.4, 32.7, 9.0, NOW), now_ms=NOW)
    store._db.execute(
        "INSERT INTO fixes(latitude,longitude,accuracy_m,observed_at_ms,provider) VALUES (?,?,?,?,?)",
        (0.3, 32.6, 8.0, old, "gpsd-gnss"),
    )
    assert len(store.pending()) == 2
    assert store.purge_expired(now_ms=NOW) == 1
    assert len(store.pending()) == 1
    latest = store.latest(now_ms=NOW)
    assert latest is not None and latest["latitude"] == 0.4
    store.close()


@pytest.mark.parametrize("retention", [0, -1, 366, True, 1.5, "30"])
def test_local_location_retention_rejects_invalid_values(tmp_path, retention):
    with pytest.raises(ValueError, match="between 1 and 365"):
        LastSeenStore(tmp_path / f"invalid-retention-{retention}.db", retention_days=retention)
