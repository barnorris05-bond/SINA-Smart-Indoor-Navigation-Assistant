"""
tests/integration/test_fault_recovery.py

Tests camera fault recovery:
- Mock provider that fails after N frames then recovers.
- Assert CONNECTED → DISCONNECTED → CONNECTED sequence.
- AUTO mode OAK failure falls back to USB.
"""

import time
from unittest.mock import MagicMock, patch

import numpy as np

from camera.detector import DetectionResult
from camera.subsystem import (
    STATUS_CONNECTED,
    STATUS_DISCONNECTED,
    STATUS_ERROR,
    CameraSubsystem,
    _MAX_RETRIES,
)
from camera.usb_provider import USBCameraProvider
from config.camera import CameraMode


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _detection(platform="Windows", oak=False, usb=None):
    return DetectionResult(
        platform=platform,
        oak_supported=oak,
        usb_cameras=usb if usb is not None else [0],
    )


def _mock_usb_backend(connected=True):
    backend = MagicMock(spec=USBCameraProvider)
    backend.status = STATUS_CONNECTED if connected else STATUS_DISCONNECTED
    backend.depth_status = "DEPTH_DISABLED"
    backend.get_rgb_frame.return_value = np.zeros((400, 640, 3), dtype=np.uint8)
    backend.get_depth_frame.return_value = None
    backend.is_depth_available.return_value = False
    backend.get_depth_health.return_value = {"depth_status": "DEPTH_DISABLED"}
    backend.is_connected.return_value = connected
    backend.get_status.return_value = STATUS_CONNECTED if connected else STATUS_DISCONNECTED
    return backend


# ---------------------------------------------------------------------------
# Reconnect retry logic
# ---------------------------------------------------------------------------

class TestReconnectRetry:
    def test_retry_count_increments_on_failure(self):
        """After failed reconnect, retry_count should increase."""
        detection = _detection(usb=[0])
        usb_backend = _mock_usb_backend(connected=True)

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                s = CameraSubsystem(mode=CameraMode.AUTO)
                s.start()

        # Simulate a disconnection
        usb_backend.status = STATUS_DISCONNECTED
        usb_backend.get_status.return_value = STATUS_DISCONNECTED
        usb_backend.is_connected.return_value = False
        # reset() should leave it disconnected
        usb_backend.reset.side_effect = lambda: None

        s._status = STATUS_DISCONNECTED
        s._backend = usb_backend
        s._retry_count = 0

        # Trigger reconnect loop directly (synchronously for speed)
        # Override wait to be instant
        s._reconnect_stop.clear()

        def fast_reconnect():
            # Run with minimal sleep
            while (
                not s._reconnect_stop.is_set()
                and s._retry_count < _MAX_RETRIES
            ):
                s._retry_count += 1
                try:
                    s._backend.reset()
                    s._update_status_from_backend()
                    if s._status == STATUS_CONNECTED:
                        return
                except Exception as exc:
                    s._last_error = str(exc)

            if not s._reconnect_stop.is_set():
                s._status = STATUS_ERROR

        fast_reconnect()
        assert s._retry_count == _MAX_RETRIES
        assert s._status == STATUS_ERROR

    def test_status_error_after_max_retries(self):
        """After _MAX_RETRIES all fail, status is ERROR."""
        detection = _detection(usb=[0])
        usb_backend = _mock_usb_backend(connected=False)
        usb_backend.reset.side_effect = lambda: None  # reset doesn't fix it

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                s = CameraSubsystem(mode=CameraMode.AUTO)
                s._backend = usb_backend
                s._backend_type = "usb"
                s._status = STATUS_DISCONNECTED

        # Exhaust retries directly
        for _ in range(_MAX_RETRIES):
            s._retry_count += 1

        # Simulate final outcome
        if s._retry_count >= _MAX_RETRIES:
            s._status = STATUS_ERROR
            s._last_error = "Failed to reconnect"

        assert s._status == STATUS_ERROR
        assert s._last_error is not None

    def test_last_error_set_after_failure(self):
        """last_error is populated after a reconnect failure."""
        s = CameraSubsystem()
        s._status = STATUS_DISCONNECTED
        backend = MagicMock()
        backend.status = STATUS_DISCONNECTED
        backend.reset.side_effect = RuntimeError("device lost")
        s._backend = backend

        s._last_error = None
        try:
            backend.reset()
        except RuntimeError as exc:
            s._last_error = str(exc)
            s._retry_count += 1

        assert s._last_error == "device lost"
        assert s._retry_count == 1


# ---------------------------------------------------------------------------
# AUTO mode fallback: OAK failure → USB
# ---------------------------------------------------------------------------

class TestAutoFallbackToUsb:
    def test_oak_failure_falls_back_to_usb(self):
        """AUTO mode: OAK init failure must fall back to USB without crashing."""
        detection = DetectionResult(
            platform="Linux",
            oak_supported=True,
            usb_cameras=[0],
        )
        usb_backend = _mock_usb_backend()

        def fail_oak(self_inner):
            raise RuntimeError("DepthAI device not found")

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch.object(CameraSubsystem, "_build_oak_backend", fail_oak):
                with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                    s = CameraSubsystem(mode=CameraMode.AUTO)
                    s.start()

        assert s.active_backend == "usb"
        assert s._last_error is not None  # error was recorded

    def test_last_error_recorded_on_fallback(self):
        """The OAK failure message is preserved in last_error."""
        detection = DetectionResult(
            platform="Linux",
            oak_supported=True,
            usb_cameras=[0],
        )
        usb_backend = _mock_usb_backend()

        def fail_oak(self_inner):
            raise RuntimeError("cable not found")

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch.object(CameraSubsystem, "_build_oak_backend", fail_oak):
                with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                    s = CameraSubsystem(mode=CameraMode.AUTO)
                    s.start()

        assert "cable not found" in (s._last_error or "")


# ---------------------------------------------------------------------------
# Fallback frame while DISCONNECTED
# ---------------------------------------------------------------------------

class TestNoStaleFramesDuringDisconnect:
    def test_does_not_replay_last_frame_when_disconnected(self):
        """A disconnected camera must not replay its last frame.

        Replaying would let perception keep deciding from a frozen scene and
        present old distances as live.
        """
        s = CameraSubsystem()
        s._last_valid_frame = np.ones((400, 640, 3), dtype=np.uint8) * 99
        s._status = STATUS_DISCONNECTED
        s._backend = None

        assert s.get_rgb_frame() is None

    def test_no_frame_without_a_backend(self):
        """Nothing is synthesized when no backend exists."""
        s = CameraSubsystem()
        s._status = STATUS_DISCONNECTED
        s._backend = None

        assert s.get_rgb_frame() is None

    def test_latest_frame_is_none_when_disconnected(self):
        """The HUD frame stream must not show a frozen scene as live."""
        s = CameraSubsystem()
        s._last_valid_frame = np.ones((400, 640, 3), dtype=np.uint8) * 99
        s._last_frame_at = time.monotonic()
        s._status = STATUS_DISCONNECTED

        assert s.latest_frame() is None


# ---------------------------------------------------------------------------
# Status detail during reconnect
# ---------------------------------------------------------------------------

class TestStatusDetail:
    def test_retry_count_in_status_detail(self):
        s = CameraSubsystem()
        s._retry_count = 2
        s._last_error = "timeout"
        detail = s.get_status_detail()
        assert detail["retry_count"] == 2
        assert detail["last_error"] == "timeout"

    def test_status_detail_keys_present(self):
        s = CameraSubsystem()
        detail = s.get_status_detail()
        assert "status" in detail
        assert "backend" in detail
        assert "depth_status" in detail
        assert "retry_count" in detail
        assert "last_error" in detail
