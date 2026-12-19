"""Explicitly armed webcam photos and bounded MP4 clips stored on the laptop.

The capture LED stays under operating-system/hardware control. Does not
implement hidden capture, background audio, or remote upload.
"""
from __future__ import annotations

from dataclasses import dataclass
import heapq
import hashlib
import re
import os
from pathlib import Path
import threading
import time
import uuid
from typing import Any, Callable

from .storage_policy import EvidenceStoragePolicy, StorageLimitExceeded
from .evidence_crypto import (
    EvidenceCryptoError, decrypt_to_temp, encrypt_bytes, encrypt_file, encrypted_size,
)
from .identity import get_evidence_key


class CaptureUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class VideoResult:
    id: str
    frames: int
    file_bytes: int
    relative_file: str


class EvidenceRecorder:
    """Single-owner camera lifecycle, no duplicated camera opens during recording.

    Never reports recording success until a decodable frame has been written.
    A bounded clip ends automatically; caller must stop explicitly to receive
    its result. Evidence stays under a private user-specific directory.
    """
    def __init__(self, directory: str | Path, *, cv2_module: Any | None = None,
                 max_duration_seconds: float = 180.0, max_total_bytes: int = 2 * 1024**3):
        self.directory = Path(directory)
        if self.directory.is_symlink():
            raise CaptureUnavailable("Evidence directory must not be a symlink")
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.directory.is_dir() or self.directory.is_symlink():
            raise CaptureUnavailable("Evidence directory is not a safe directory")
        self._encryption_key = get_evidence_key(self.directory.parent)
        if os.name == "posix":
            self.directory.chmod(0o700)
        self._cv2 = cv2_module
        self._lock = threading.RLock()
        self._capture = None
        self._writer = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last_frame = None
        self._current_id: str | None = None
        self._file: Path | None = None
        self._frames = 0
        self._failure: str | None = None
        self._last_result: VideoResult | None = None
        self.max_duration_seconds = min(max(1.0, float(max_duration_seconds)), 300.0)
        self.max_file_bytes = 128 * 1024 * 1024  # plaintext bound for individual evidence clips
        self.storage_policy = EvidenceStoragePolicy(self.directory, limit_bytes=max_total_bytes)
        self._decrypt_dir = self.directory / ".decrypted"
        self._prepare_private_decrypt_directory()
        self._migrate_legacy_plaintext_evidence()
        self._recover_interrupted_recordings()

    @property
    def recording(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def _import_cv2(self):
        if self._cv2 is None:
            try:
                import cv2
            except ImportError as exc:
                raise CaptureUnavailable("OpenCV capture is not installed") from exc
            self._cv2 = cv2
        return self._cv2

    def _open(self):
        cv2 = self._import_cv2()
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            cap.release()
            raise CaptureUnavailable("Camera not available or permission denied")
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def snapshot(self) -> bytes:
        """Read a single current JPEG frame, without leaving the camera open."""
        cv2 = self._import_cv2()
        with self._lock:
            frame = self._last_frame.copy() if self._last_frame is not None and self.recording else None
            if frame is None:
                # Protect shared device access: never open a second handle
                # while the recording worker is active.
                if self.recording:
                    raise CaptureUnavailable("Waiting for first recording frame")
                cap = self._open()
                try:
                    ok, frame = cap.read()
                    if not ok:
                        raise CaptureUnavailable("Camera did not produce a frame")
                finally:
                    cap.release()
            ok, jpeg = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if not ok:
                raise CaptureUnavailable("Unable to encode JPEG")
            return jpeg.tobytes()

    def list_evidence(self, *, limit: int = 100) -> list[dict[str, str | int]]:
        """Bounded owner-only inventory. No symlink, hidden or partial-file leaks.

        Return file metadata only; downloading still requires the independently
        signed /api/evidence/{kind}/{id} route.
        """
        if not 1 <= limit <= 100:
            raise ValueError("Evidence list limit must be 1..100")
        # The current MP4 file is writable before its footer is finalized.
        # Exclude MP4 files while recording rather than exposing a partial clip.
        include_videos = not self.recording

        def files():
            try:
                for path in self.directory.iterdir():
                    match = re.fullmatch(r"(photo|video)-([0-9a-f]{32})\.(jpg|mp4)\.lwenc", path.name)
                    if match is None or (match.group(1) == "photo") != (match.group(3) == "jpg"):
                        continue
                    if match.group(1) == "video" and not include_videos:
                        continue
                    try:
                        if path.is_symlink() or not path.is_file():
                            continue
                        stat = path.stat()
                    except OSError:
                        continue
                    if not 0 < stat.st_size <= self.max_file_bytes + 65_536:
                        continue
                    yield {
                        "kind": match.group(1),
                        "id": match.group(2),
                        "size_bytes": stat.st_size,
                        "modified_at_ms": stat.st_mtime_ns // 1_000_000,
                    }
            except OSError:
                return

        return heapq.nlargest(limit, files(), key=lambda item: (item["modified_at_ms"], item["id"]))

    def take_photo(self) -> dict[str, str | int]:
        return self.store_photo(self.snapshot())

    def store_photo(self, jpeg: bytes) -> dict[str, str | int]:
        """Save the most recently viewed WebRTC frame as well as on-demand JPEGs."""
        if not isinstance(jpeg, bytes) or not 4 <= len(jpeg) <= 16_000_000:
            raise CaptureUnavailable("Invalid JPEG image")
        if not jpeg.startswith(b"\xff\xd8") or not jpeg.endswith(b"\xff\xd9"):
            raise CaptureUnavailable("Frame is not JPEG encoded")
        # Reservation and durable write are one critical section. The person
        # monitor and paired gateway may save evidence concurrently.
        with self._lock:
            encrypted_bytes = encrypted_size(len(jpeg))
            self.storage_policy.require_room(encrypted_bytes)
            clip_id = uuid.uuid4().hex
            filename = f"photo-{clip_id}.jpg.lwenc"
            path = self.directory / filename
            try:
                stored_bytes = encrypt_bytes(
                    jpeg, path, kind="photo", evidence_id=clip_id,
                    key=self._encryption_key,
                )
            except (EvidenceCryptoError, OSError) as exc:
                raise CaptureUnavailable("Could not securely store the photograph") from exc
            return {"id": clip_id, "kind": "photo", "filename": filename,
                    "size_bytes": stored_bytes}

    def start_recording(self) -> str:
        with self._lock:
            # The worker can finish autonomously on the duration/quota cap.
            # Preserve that completed clip until stop_recording() finalizes it;
            # never overwrite _thread/_last_result and lose forensic evidence.
            if self._thread is not None:
                raise CaptureUnavailable("Finish the previous clip before starting another")
            # Retry protection of any earlier raw recording before creating a new one.
            self._recover_interrupted_recordings()
            self.storage_policy.require_room(8 * 1024 * 1024)
            cv2 = self._import_cv2()
            cap = self._open()
            writer = None
            path = None
            try:
                ok, first = cap.read()
                if not ok:
                    raise CaptureUnavailable("No initial video frame")
                height, width = first.shape[:2]
                if width < 64 or height < 64:
                    raise CaptureUnavailable("Invalid camera frame dimensions")
                fps = cap.get(cv2.CAP_PROP_FPS)
                fps = float(fps) if 1 <= fps <= 60 else 15.0
                clip_id = uuid.uuid4().hex
                # Raw encoder output is temporary and is never listed or downloaded.
                pending_dir = self.directory / ".pending"
                pending_dir.mkdir(mode=0o700, exist_ok=True)
                if pending_dir.is_symlink():
                    raise CaptureUnavailable("Pending evidence directory is unsafe")
                if os.name == "posix":
                    pending_dir.chmod(0o700)
                path = pending_dir / f"video-{clip_id}.recording.mp4"
                writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'mp4v'), fps, (width, height))
                if not writer.isOpened():
                    raise CaptureUnavailable("MP4 encoder unavailable on this system")
                if os.name == 'posix':
                    path.chmod(0o600)
                self._capture, self._writer = cap, writer
                self._current_id, self._file = clip_id, path
                self._frames = 0
                self._failure = None
                self._last_result = None
                self._stop.clear()
                self._last_frame = first.copy()
                self._thread = threading.Thread(target=self._record_loop, args=(first,), daemon=True,
                                                name='LaptopWatch-VideoRecorder')
                self._thread.start()
                return clip_id
            except Exception:
                if writer is not None:
                    writer.release()
                cap.release()
                if path is not None:
                    try:
                        path.unlink(missing_ok=True)
                        path.parent.rmdir()
                    except OSError:
                        pass
                self._capture = self._writer = self._last_frame = None
                self._current_id = self._file = self._thread = None
                raise

    def _record_loop(self, first) -> None:
        start = time.monotonic()
        try:
            with self._lock:
                self._writer.write(first)
                self._frames += 1
            while not self._stop.is_set() and time.monotonic() - start < self.max_duration_seconds:
                ok, frame = self._capture.read()
                if not ok:
                    self._failure = "Camera stopped producing frames"
                    break
                with self._lock:
                    self._writer.write(frame)
                    self._last_frame = frame.copy()
                    self._frames += 1
                    if self._frames % 60 == 0 and self._file and self._file.exists():
                        current_size = self._file.stat().st_size
                        if current_size >= self.max_file_bytes:
                            self._failure = "Recording stopped at the 128 MiB clip limit"
                            break
                        try:
                            self.storage_policy.require_room(encrypted_size(current_size))
                        except (StorageLimitExceeded, ValueError):
                            self._failure = "Recording stopped at the evidence storage quota"
                            break
        except Exception:
            self._failure = "Camera encoder failed"
        finally:
            with self._lock:
                try:
                    if self._writer:
                        self._writer.release()
                finally:
                    if self._capture:
                        self._capture.release()
                self._capture = self._writer = self._last_frame = None
                if self._file and self._file.exists():
                    raw_path = self._file
                    size = raw_path.stat().st_size
                    if self._frames == 0 or size == 0:
                        raw_path.unlink(missing_ok=True)
                    else:
                        evidence_id = self._current_id or ''
                        final_path = self.directory / f"video-{evidence_id}.mp4.lwenc"
                        try:
                            stored_bytes = encrypt_file(
                                raw_path, final_path, kind="video",
                                evidence_id=evidence_id, key=self._encryption_key,
                            )
                        except (EvidenceCryptoError, OSError):
                            final_path.unlink(missing_ok=True)
                            # Keep the raw recording under the private .pending
                            # directory. A later start or process restart retries
                            # encryption; do not destroy the only evidence copy.
                            self._failure = "Evidence encryption failed; the recording is preserved privately for retry"
                        else:
                            self._last_result = VideoResult(
                                evidence_id, self._frames, stored_bytes, final_path.name
                            )
                            raw_path.unlink(missing_ok=True)
                            try:
                                raw_path.parent.rmdir()
                            except OSError:
                                pass
                self._file = None

    def stop_recording(self) -> VideoResult:
        with self._lock:
            thread = self._thread
            if thread is None:
                raise CaptureUnavailable("No active video session")
            self._stop.set()
        thread.join(timeout=8)
        if thread.is_alive():
            raise CaptureUnavailable("Recording termination timed out")
        with self._lock:
            self._thread = None
            result = self._last_result
            if self._failure is not None:
                raise CaptureUnavailable(self._failure)
            if result is None:
                raise CaptureUnavailable("Video has no completed frames")
            return result

    @staticmethod
    def _files_match(left: Path, right: Path) -> bool:
        """Compare complete file contents without loading media into memory."""
        digests = []
        for path in (left, right):
            digest = hashlib.sha256()
            with path.open("rb") as source:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
            digests.append(digest.digest())
        return digests[0] == digests[1]

    def _prepare_private_decrypt_directory(self) -> None:
        self._decrypt_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self._decrypt_dir.is_symlink() or not self._decrypt_dir.is_dir():
            raise CaptureUnavailable("Private evidence download directory is unsafe")
        if os.name == "posix":
            self._decrypt_dir.chmod(0o700)
        # A process crash can leave a plaintext download behind. Do not delete
        # another active operation's file; only reap files older than one hour.
        cutoff = time.time() - 3600
        for item in self._decrypt_dir.iterdir():
            try:
                if (item.is_file() and not item.is_symlink() and
                        item.stat().st_mtime < cutoff):
                    item.unlink(missing_ok=True)
            except OSError:
                continue

    def _migrate_legacy_plaintext_evidence(self) -> None:
        """Encrypt earlier JPEG/MP4 vault files without dropping customer media."""
        patterns = (
            (re.compile(r"photo-([0-9a-f]{32})\.jpg"), "photo", ".jpg"),
            (re.compile(r"video-([0-9a-f]{32})\.mp4"), "video", ".mp4"),
        )
        for raw_path in self.directory.iterdir():
            match = None
            kind = ""
            extension = ""
            for pattern, candidate_kind, candidate_extension in patterns:
                match = pattern.fullmatch(raw_path.name)
                if match:
                    kind, extension = candidate_kind, candidate_extension
                    break
            if match is None:
                continue
            if raw_path.is_symlink() or not raw_path.is_file():
                raise CaptureUnavailable("Legacy evidence path is unsafe; migration stopped")
            stat = raw_path.stat()
            if stat.st_nlink != 1 or not 1 <= stat.st_size <= self.max_file_bytes:
                raise CaptureUnavailable("Legacy evidence cannot be safely migrated; migration stopped")
            evidence_id = match.group(1)
            encrypted_path = self.directory / f"{kind}-{evidence_id}{extension}.lwenc"
            if encrypted_path.exists():
                try:
                    verified = decrypt_to_temp(
                        encrypted_path, kind=kind, evidence_id=evidence_id,
                        key=self._encryption_key, temp_dir=self._decrypt_dir,
                        max_plaintext_bytes=self.max_file_bytes,
                    )
                    try:
                        if not self._files_match(raw_path, verified):
                            raise CaptureUnavailable("Legacy and encrypted evidence differ; preserving original")
                    finally:
                        verified.unlink(missing_ok=True)
                except EvidenceCryptoError as exc:
                    raise CaptureUnavailable("Existing encrypted evidence failed migration validation") from exc
            else:
                try:
                    encrypt_file(
                        raw_path, encrypted_path, kind=kind, evidence_id=evidence_id,
                        key=self._encryption_key,
                    )
                    verified = decrypt_to_temp(
                        encrypted_path, kind=kind, evidence_id=evidence_id,
                        key=self._encryption_key, temp_dir=self._decrypt_dir,
                        max_plaintext_bytes=self.max_file_bytes,
                    )
                    try:
                        if not self._files_match(raw_path, verified):
                            encrypted_path.unlink(missing_ok=True)
                            raise CaptureUnavailable("Encrypted migration did not preserve original evidence")
                    finally:
                        verified.unlink(missing_ok=True)
                except (EvidenceCryptoError, OSError) as exc:
                    raise CaptureUnavailable(
                        "Legacy evidence encryption failed; the desktop gateway is not started"
                    ) from exc
            raw_path.unlink(missing_ok=True)

    def _recover_interrupted_recordings(self) -> None:
        """Encrypt validly named bytes left by a process crash before startup."""
        pending = self.directory / ".pending"
        if not pending.exists():
            return
        if pending.is_symlink() or not pending.is_dir():
            raise CaptureUnavailable("Pending evidence directory is unsafe")
        for raw_path in pending.iterdir():
            match = re.fullmatch(r"video-([0-9a-f]{32})\.recording\.mp4", raw_path.name)
            if match is None:
                continue
            if raw_path.is_symlink() or not raw_path.is_file():
                raise CaptureUnavailable("Interrupted evidence file is unsafe")
            if raw_path.stat().st_size == 0:
                raw_path.unlink(missing_ok=True)
                continue
            stat = raw_path.stat()
            if not 0 < stat.st_size <= self.max_file_bytes:
                raise CaptureUnavailable("Interrupted recording exceeds the supported recovery size")
            evidence_id = match.group(1)
            destination = self.directory / f"video-{evidence_id}.mp4.lwenc"
            if destination.exists():
                # A crash can happen after atomic publication but before raw cleanup.
                try:
                    verified = decrypt_to_temp(
                        destination, kind="video", evidence_id=evidence_id,
                        key=self._encryption_key, temp_dir=self._decrypt_dir,
                        max_plaintext_bytes=self.max_file_bytes,
                    )
                    try:
                        if not self._files_match(raw_path, verified):
                            raise CaptureUnavailable("Recovered video differs from encrypted evidence; preserving raw recording")
                    finally:
                        verified.unlink(missing_ok=True)
                except EvidenceCryptoError as exc:
                    raise CaptureUnavailable("Existing evidence failed recovery authentication") from exc
            else:
                try:
                    encrypt_file(
                        raw_path, destination, kind="video", evidence_id=evidence_id,
                        key=self._encryption_key,
                    )
                    verified = decrypt_to_temp(
                        destination, kind="video", evidence_id=evidence_id,
                        key=self._encryption_key, temp_dir=self._decrypt_dir,
                        max_plaintext_bytes=self.max_file_bytes,
                    )
                    try:
                        if not self._files_match(raw_path, verified):
                            destination.unlink(missing_ok=True)
                            raise CaptureUnavailable("Recovered evidence encryption did not preserve raw recording")
                    finally:
                        verified.unlink(missing_ok=True)
                except (EvidenceCryptoError, OSError) as exc:
                    raise CaptureUnavailable(
                        "Could not secure an interrupted recording; the gateway is not started"
                    ) from exc
            raw_path.unlink(missing_ok=True)
        try:
            pending.rmdir()
        except OSError:
            # Unknown recovery artifacts are never deleted implicitly.
            pass

    def materialize_decrypted(self, kind: str, evidence_id: str) -> Path:
        """Return a private temporary copy only after full file authentication."""
        if kind not in {"photo", "video"} or re.fullmatch(r"[0-9a-f]{32}", evidence_id) is None:
            raise CaptureUnavailable("Evidence not found")
        extension = "jpg" if kind == "photo" else "mp4"
        encrypted_path = self.directory / f"{kind}-{evidence_id}.{extension}.lwenc"
        with self._lock:
            if encrypted_path.is_symlink() or not encrypted_path.is_file():
                raise CaptureUnavailable("Evidence not found")
            if encrypted_path.stat().st_nlink != 1:
                raise CaptureUnavailable("Evidence file has an unsafe hard-link count")
            try:
                return decrypt_to_temp(
                    encrypted_path, kind=kind, evidence_id=evidence_id,
                    key=self._encryption_key, temp_dir=self._decrypt_dir,
                    max_plaintext_bytes=self.max_file_bytes,
                )
            except EvidenceCryptoError as exc:
                raise CaptureUnavailable("Evidence failed authenticated decryption") from exc

    def purge_expired(self, *, retention_days: int) -> int:
        """Explicit owner maintenance only; regular deletion is not secure erasure."""
        with self._lock:
            active_name = self._file.name if self.recording and self._file else None
            return self.storage_policy.purge_expired(days=retention_days, active_file=active_name)

    def stop_if_recording(self) -> None:
        with self._lock:
            active = self._thread is not None
        if active:
            self.stop_recording()
