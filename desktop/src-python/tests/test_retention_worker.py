import threading

import pytest

from laptopwatch.retention import RetentionWorker


class Store:
    def __init__(self, *, fail=False):
        self.calls = 0
        self.fail = fail
        self.called = threading.Event()

    def purge_expired(self):
        self.calls += 1
        self.called.set()
        if self.fail:
            raise OSError("disk is read only")
        return 3


def test_retention_worker_runs_each_store_and_reports_last_success():
    first, second = Store(), Store()
    worker = RetentionWorker([first, second])
    assert worker.run_once() == 6
    assert first.calls == 1
    assert second.calls == 1
    assert worker.last_success_at is not None
    assert worker.last_error is None


def test_retention_worker_runs_periodically_and_stops():
    store = Store()
    worker = RetentionWorker([store], interval_seconds=60)
    worker.start()
    assert store.called.wait(timeout=2)
    worker.stop()
    assert worker.last_success_at is not None


def test_retention_worker_records_cleanup_errors_without_crashing():
    store = Store(fail=True)
    worker = RetentionWorker([store])
    with pytest.raises(OSError):
        worker.run_once()
    worker.start()
    assert store.called.wait(timeout=2)
    deadline = __import__("time").monotonic() + 2
    while worker.last_error is None and __import__("time").monotonic() < deadline:
        __import__("time").sleep(0.01)
    worker.stop()
    assert worker.last_error == "OSError"


@pytest.mark.parametrize("interval", [0, 1, 59, 86401, True])
def test_retention_worker_rejects_unsafe_intervals(tmp_path, interval):
    with pytest.raises(ValueError, match="between 60 and 86400"):
        RetentionWorker([Store()], interval_seconds=interval)
