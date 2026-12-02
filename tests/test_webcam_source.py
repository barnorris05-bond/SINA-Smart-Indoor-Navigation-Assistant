"""
tests/test_webcam_source.py

Tests for WebcamFrameSource and CLI --webcam integration (Phase 13 / Wave 2).
"""

import threading
import time
from unittest.mock import MagicMock, patch
import numpy as np
import pytest

from app.cli import build_parser, plan_run, CliError
from camera.device import FrameSourceError
from camera.webcam import WebcamFrameSource


def test_cli_parser_webcam():
    p = build_parser()
    args = p.parse_args(["--webcam", "0", "--headless"])
    assert args.webcam == "0"
    plan = plan_run(args)
    assert plan.source_kind == "webcam"
    assert plan.path == 0

    args_url = p.parse_args(["--webcam", "http://192.168.1.50:8080/video", "--headless"])
    plan_url = plan_run(args_url)
    assert plan_url.source_kind == "webcam"
    assert plan_url.path == "http://192.168.1.50:8080/video"


def test_cli_webcam_rejects_loop():
    p = build_parser()
    args = p.parse_args(["--webcam", "0", "--loop"])
    with pytest.raises(CliError):
        plan_run(args)


def test_webcam_source_name_redacts_url_credentials_and_secret_paths():
    source = WebcamFrameSource(
        "rtsp://alice:secret@192.168.1.50:554/private/token?access_token=hidden"
    )

    assert source.name == "stream:rtsp://192.168.1.50:554"
    assert "alice" not in source.name
    assert "secret" not in source.name
    assert "token" not in source.name
    assert "hidden" not in source.name


def test_webcam_source_name_formats_ipv6_authority():
    source = WebcamFrameSource("http://[2001:db8::1]:8080/video")

    assert source.name == "stream:http://[2001:db8::1]:8080"


def test_webcam_source_open_failure():
    mock_cv2 = MagicMock()
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = False
    mock_cv2.VideoCapture.return_value = mock_cap

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=99)
        with pytest.raises(FrameSourceError):
            src.open()


def test_webcam_open_fails_if_capture_never_produces_a_frame(monkeypatch):
    mock_cv2 = MagicMock()
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.read.return_value = (False, None)
    mock_cv2.VideoCapture.return_value = mock_cap
    monkeypatch.setattr(WebcamFrameSource, "INITIAL_FRAME_TIMEOUT_S", 0.05)

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=99)
        with pytest.raises(FrameSourceError, match="produced no frame"):
            src.open()
        assert src._thread is None


def test_webcam_source_read_frame():
    fake_img = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_cv2 = MagicMock()
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.read.return_value = (True, fake_img)
    mock_cv2.VideoCapture.return_value = mock_cap

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=0)
        src.open()
        try:
            frame = src.read()
            assert frame is not None
            assert frame.image.shape == (480, 640, 3)
            assert frame.source == "webcam:0"
            assert src.is_live is True
        finally:
            src.close()


def test_webcam_does_not_replay_a_captured_frame():
    """Each camera image is delivered at most once to prevent ghost detections."""
    fake_img = np.zeros((48, 64, 3), dtype=np.uint8)
    mock_cv2 = MagicMock()
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True

    reads = [(True, fake_img)]
    def _read():
        return reads.pop(0) if reads else (False, None)
    mock_cap.read.side_effect = _read
    mock_cv2.VideoCapture.return_value = mock_cap

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=0)
        src.open()
        try:
            first = src.read()
            assert first is not None
            import time as _time
            _time.sleep(0.15)
            assert src.read() is None
        finally:
            src.close()


def test_webcam_reports_device_loss_instead_of_replaying_a_frozen_frame():
    """A disconnected camera must not keep feeding the pipeline old pixels."""
    fake_img = np.zeros((48, 64, 3), dtype=np.uint8)
    mock_cv2 = MagicMock()
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True

    reads = [(True, fake_img)]
    def _read():
        return reads.pop(0) if reads else (False, None)
    mock_cap.read.side_effect = _read
    mock_cv2.VideoCapture.return_value = mock_cap

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=0)
        src.open()
        try:
            assert src.read() is not None
            # The captured image is delivered once, never replayed.
            time.sleep(0.2)
            assert src.read() is None
            # Beyond it, the device is reported as lost.
            time.sleep(WebcamFrameSource.STALL_AFTER_S + 0.4)
            assert src.read() is None
        finally:
            src.close()


def test_webcam_recovers_after_a_brief_capture_interruption():
    fake_img = np.zeros((48, 64, 3), dtype=np.uint8)
    mock_cv2 = MagicMock()

    failing_cap = MagicMock()
    failing_cap.isOpened.return_value = True
    first = [(True, fake_img)]
    def _failing_read():
        return first.pop(0) if first else (False, None)
    failing_cap.read.side_effect = _failing_read

    healthy_cap = MagicMock()
    healthy_cap.isOpened.return_value = True
    healthy_cap.read.return_value = (True, fake_img)

    mock_cv2.VideoCapture.side_effect = [failing_cap, healthy_cap]

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=0)
        src.open()
        try:
            assert src.read() is not None
            deadline = time.time() + 3.0
            recovered = False
            while time.time() < deadline:
                frame = src.read()
                if frame is not None and frame.timestamp > 0.3:
                    recovered = True
                    break
                time.sleep(0.1)
            assert recovered, "capture should resume after a brief interruption"
            capture_threads = [
                t for t in threading.enumerate()
                if t.name.startswith("sina-webcam-capture") and t.is_alive()
            ]
            assert len(capture_threads) == 1, "recovery must not spawn a second capture thread"
        finally:
            src.close()


def test_webcam_timestamps_advance_for_new_captures():
    fake_img = np.zeros((48, 64, 3), dtype=np.uint8)
    mock_cv2 = MagicMock()
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.read.return_value = (True, fake_img)
    mock_cv2.VideoCapture.return_value = mock_cap

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=0)
        src.open()
        try:
            import time as _time
            _time.sleep(0.25)
            frames = []
            deadline = time.time() + 2.0
            while len(frames) < 3 and time.time() < deadline:
                frame = src.read()
                if frame is not None:
                    frames.append(frame)
                else:
                    time.sleep(0.01)
            assert len(frames) == 3
            timestamps = [f.timestamp for f in frames]
            assert timestamps == sorted(timestamps)
            assert timestamps[-1] > 0.0
        finally:
            src.close()
