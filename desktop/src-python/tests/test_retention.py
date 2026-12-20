import time

import pytest

from laptopwatch.incidents import IncidentStore


def test_incident_retention_expires_records_on_access_and_explicit_purge(tmp_path):
    store = IncidentStore(tmp_path / "incidents.db", retention_days=2)
    now = time.time_ns() // 1_000_000
    store.add(0.8, None, now_ms=now)
    store._db.execute(
        "INSERT INTO incidents(observed_at_ms,kind,confidence,evidence_id) VALUES (?,?,?,?)",
        (now - 3 * 86_400_000, "person_verified", 0.9, None),
    )
    assert store.purge_expired(now_ms=now) == 1
    rows = store.recent()
    assert len(rows) == 1
    assert rows[0]["confidence"] == 0.8
    store.close()


@pytest.mark.parametrize("retention", [0, -1, 366, True, 1.5, "30"])
def test_incident_retention_rejects_invalid_values(tmp_path, retention):
    with pytest.raises(ValueError, match="between 1 and 365"):
        IncidentStore(tmp_path / f"invalid-{retention}.db", retention_days=retention)
