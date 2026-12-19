"""Regression tests for evidence-loss and partially-written media defects."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
import pytest

from laptopwatch.evidence import EvidenceRecorder, CaptureUnavailable


JPEG = bytes((0xff, 0xd8)) + b'actual-photo-bytes' + bytes((0xff, 0xd9))


def test_finished_recording_cannot_be_replaced_before_finalization(tmp_path):
    recorder = EvidenceRecorder(tmp_path)
    completed = threading.Thread(target=lambda: None)
    completed.start()
    completed.join()
    recorder._thread = completed
    recorder._last_result = object()  # must not be discarded
    with pytest.raises(CaptureUnavailable, match="Finish the previous clip"):
        recorder.start_recording()
    assert recorder._thread is completed
    assert recorder._last_result is not None


class DummyFrame:
    shape = (480, 640, 3)
    def copy(self):
        return self


class DummyCapture:
    def __init__(self):
        self.released = False
    def isOpened(self):
        return True
    def set(self, *_args):
        return True
    def get(self, *_args):
        return 15
    def read(self):
        return True, DummyFrame()
    def release(self):
        self.released = True


class FailingEncoder:
    def __init__(self):
        self.released = False
    def isOpened(self):
        return False
    def release(self):
        self.released = True


class DummyOpenCV:
    CAP_PROP_BUFFERSIZE = 1
    CAP_PROP_FPS = 2
    def __init__(self):
        self.camera = DummyCapture()
        self.encoder = FailingEncoder()
    def VideoCapture(self, *_args):
        return self.camera
    def VideoWriter(self, *_args):
        return self.encoder
    def VideoWriter_fourcc(self, *_args):
        return 0


def test_failed_mp4_encoder_releases_camera_and_does_not_mark_active(tmp_path):
    driver = DummyOpenCV()
    recorder = EvidenceRecorder(tmp_path, cv2_module=driver)
    with pytest.raises(CaptureUnavailable, match="MP4 encoder"):
        recorder.start_recording()
    assert driver.camera.released
    assert driver.encoder.released
    assert recorder._thread is None
    assert recorder._capture is None and recorder._writer is None
    assert list(tmp_path.rglob("video-*.recording.mp4")) == []


def test_concurrent_jpeg_saves_are_durable_and_unique(tmp_path):
    recorder = EvidenceRecorder(tmp_path)
    with ThreadPoolExecutor(max_workers=6) as pool:
        records = list(pool.map(recorder.store_photo, [JPEG] * 12))
    assert len({record["id"] for record in records}) == 12
    for record in records:
        encrypted = (tmp_path / record["filename"]).read_bytes()
        assert b'actual-photo-bytes' not in encrypted
        plain = recorder.materialize_decrypted('photo', record["id"])
        try:
            assert plain.read_bytes() == JPEG
        finally:
            plain.unlink(missing_ok=True)
    assert recorder.storage_policy.usage().files == 12


def test_fsync_failure_removes_partial_photo(tmp_path, monkeypatch):
    recorder = EvidenceRecorder(tmp_path)
    def broken_fsync(_fd):
        raise OSError("disk write failed")
    monkeypatch.setattr("laptopwatch.evidence.os.fsync", broken_fsync)
    with pytest.raises(CaptureUnavailable, match="securely store"):
        recorder.store_photo(JPEG)
    assert list(tmp_path.glob("photo-*.jpg.lwenc")) == []


def test_interrupted_recording_is_encrypted_on_next_open(tmp_path):
    pending = tmp_path / '.pending'
    pending.mkdir()
    raw = pending / ('video-' + 'a' * 32 + '.recording.mp4')
    raw.write_bytes(b'partial-encoded-video')
    recorder = EvidenceRecorder(tmp_path)
    final = tmp_path / ('video-' + 'a' * 32 + '.mp4.lwenc')
    assert final.is_file()
    assert not raw.exists()
    assert not pending.exists()
    plain = recorder.materialize_decrypted('video', 'a' * 32)
    try:
        assert plain.read_bytes() == b'partial-encoded-video'
    finally:
        plain.unlink(missing_ok=True)


def test_legacy_plaintext_photos_and_videos_are_migrated_on_open(tmp_path):
    photo_id = 'c' * 32
    video_id = 'd' * 32
    photo = tmp_path / f'photo-{photo_id}.jpg'
    video = tmp_path / f'video-{video_id}.mp4'
    photo_bytes = bytes((0xff, 0xd8)) + b'legacy-photo' + bytes((0xff, 0xd9))
    video_bytes = bytes((0, 0, 0, 24)) + b'ftypmp42' + b'legacy-video'
    photo.write_bytes(photo_bytes)
    video.write_bytes(video_bytes)

    recorder = EvidenceRecorder(tmp_path)
    encrypted_photo = tmp_path / f'photo-{photo_id}.jpg.lwenc'
    encrypted_video = tmp_path / f'video-{video_id}.mp4.lwenc'
    assert encrypted_photo.is_file() and encrypted_video.is_file()
    assert not photo.exists() and not video.exists()
    photo_plain = recorder.materialize_decrypted('photo', photo_id)
    video_plain = recorder.materialize_decrypted('video', video_id)
    try:
        assert photo_plain.read_bytes() == photo_bytes
        assert video_plain.read_bytes() == video_bytes
        assert photo_plain.parent == tmp_path / '.decrypted'
        assert video_plain.parent == tmp_path / '.decrypted'
    finally:
        photo_plain.unlink(missing_ok=True)
        video_plain.unlink(missing_ok=True)


def test_legacy_hardlinked_evidence_fails_closed_without_deleting_original(tmp_path):
    import os
    photo_id = 'e' * 32
    original = tmp_path / f'photo-{photo_id}.jpg'
    original.write_bytes(bytes((0xff, 0xd8)) + b'photo' + bytes((0xff, 0xd9)))
    if not hasattr(os, 'link'):
        pytest.skip('Hard links unavailable')
    # The source itself is the evidence path; make a second link elsewhere.
    outside = tmp_path.parent / (tmp_path.name + '-linked-photo')
    try:
        os.link(original, outside)
    except OSError:
        pytest.skip('Hard links unavailable on this filesystem')
    try:
        with pytest.raises(CaptureUnavailable, match='safely migrated'):
            EvidenceRecorder(tmp_path)
        assert original.exists() and outside.exists()
    finally:
        outside.unlink(missing_ok=True)


def test_legacy_media_migration_preserves_original_when_encryption_fails(tmp_path, monkeypatch):
    from laptopwatch import evidence as evidence_module
    photo_id = 'f' * 32
    raw = tmp_path / f'photo-{photo_id}.jpg'
    original_bytes = bytes((0xff, 0xd8)) + b'legacy' + bytes((0xff, 0xd9))
    raw.write_bytes(original_bytes)
    original_encrypt = evidence_module.encrypt_file
    def fail_encrypt(*args, **kwargs):
        raise OSError('disk full')
    monkeypatch.setattr(evidence_module, 'encrypt_file', fail_encrypt)
    with pytest.raises(CaptureUnavailable, match='Legacy evidence encryption failed'):
        EvidenceRecorder(tmp_path)
    assert raw.is_file()
    monkeypatch.setattr(evidence_module, 'encrypt_file', original_encrypt)
    recorder = EvidenceRecorder(tmp_path)
    assert not raw.exists()
    plain = recorder.materialize_decrypted('photo', photo_id)
    try:
        assert plain.read_bytes() == original_bytes
    finally:
        plain.unlink(missing_ok=True)


def test_legacy_duplicate_encrypted_media_mismatch_preserves_original(tmp_path):
    from laptopwatch.evidence_crypto import encrypt_bytes
    photo_id = '9' * 32
    raw_bytes = bytes((0xff, 0xd8)) + b'original' + bytes((0xff, 0xd9))
    different_bytes = bytes((0xff, 0xd8)) + b'different' + bytes((0xff, 0xd9))
    raw = tmp_path / f'photo-{photo_id}.jpg'
    encrypted = tmp_path / f'photo-{photo_id}.jpg.lwenc'
    raw.write_bytes(raw_bytes)
    # The same ID already has a valid encrypted file, but it is not the legacy original.
    from laptopwatch import evidence as evidence_module
    encrypt_bytes(different_bytes, encrypted, kind='photo', evidence_id=photo_id,
                  key=evidence_module.get_evidence_key(tmp_path))
    with pytest.raises(CaptureUnavailable, match='differ'):
        EvidenceRecorder(tmp_path)
    assert raw.read_bytes() == raw_bytes
    assert encrypted.is_file()
