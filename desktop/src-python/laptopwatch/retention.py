"""Periodic local retention enforcement for sensitive local metadata stores."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Iterable
from typing import Protocol


class PurgeableStore(Protocol):
    def purge_expired(self) -> int: ...


class RetentionWorker:
    """Run store-specific bounded expiry policies while the desktop is running."""

    def __init__(self, stores: Iterable[PurgeableStore], *, interval_seconds: float = 3600.0):
        if not 60.0 <= interval_seconds <= 86_400.0:
            raise ValueError("Retention interval must be between 60 and 86400 seconds")
        self.stores = tuple(stores)
        if not self.stores:
            raise ValueError("At least one retention store is required")
        if any(not callable(getattr(store, "purge_expired", None)) for store in self.stores):
            raise TypeError("Every retention store must implement purge_expired()")
        self.interval_seconds = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._last_error: str | None = None
        self._last_success_at: int | None = None

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    @property
    def last_success_at(self) -> int | None:
        with self._lock:
            return self._last_success_at

    def run_once(self) -> int:
        deleted = 0
        for store in self.stores:
            deleted += int(store.purge_expired())
        with self._lock:
            self._last_error = None
            self._last_success_at = int(time.time())
        return deleted

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()

        def loop() -> None:
            while not self._stop.is_set():
                try:
                    self.run_once()
                except Exception as exc:
                    with self._lock:
                        self._last_error = type(exc).__name__
                    logging.getLogger(__name__).exception("Local retention cleanup failed")
                self._stop.wait(self.interval_seconds)

        self._thread = threading.Thread(
            target=loop, name="LaptopWatch-Retention", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=5.0)
            if thread.is_alive():
                raise RuntimeError("Local retention worker did not stop")
        self._thread = None
