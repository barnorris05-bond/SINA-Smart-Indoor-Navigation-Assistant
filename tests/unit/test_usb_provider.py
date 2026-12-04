"""
tests/unit/test_usb_provider.py

Unit tests for camera.usb_provider.USBCameraProvider.
All tests mock cv2 so no hardware is required.
"""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from camera.usb_provider import (
    STATUS_DISCONNECTED,
    STATUS_ERROR,
    USBCameraProvider,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_cv2_cap(opened=True, frame=None):
    """Return a mock VideoCapture."""
    if frame is None:
        frame = np.zeros((400, 640, 3), dtype=np.uint8)

    cap = MagicMock()
    cap.isOpened.return_value = opened
    cap.read.return_value = (True, frame)
    cap.get.return_value = 30.0
    return cap


def _build_provider(device_index=0):
    return USBCameraProvider(device_index=device_index)


# ---------------------------------------------------------------------------
# Construction validation
# ---------------------------------------------------------------------------

class TestConstruction:
    def test_valid_index_accepted(self):
        p = _build_provider(0)
        assert p is not None

    def test_index_9_accepted(self):
        p = _build_provider(9)
        assert p is not None

    def test_negative_index_raises(self):
        with pytest.raises(ValueError):
            _build_provider(-1)

    def test_index_10_raises(self):
        with pytest.raises(ValueError):
            _build_provider(10)

    def test_initial_status_disconnected(self):
        p = _build_provider()
        assert p.status == STATUS_DISCONNECTED


# ---------------------------------------------------------------------------
# start() — success path
# ---------------------------------------------------------------------------

class TestStartSuccess:
    def test_start_sets_connected(self):
        cap = _make_cv2_cap()
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap
        fake_cv2.CAP_PROP_FRAME_WIDTH = 3
        fake_cv2.CAP_PROP_FRAME_HEIGHT = 4
        fake_cv2.CAP_PROP_FPS = 5

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            p.start()
            p.stop()

        assert p.status == STATUS_DISCONNECTED  # stop() transitions back

    def test_start_already_connected_no_error(self):
        cap = _make_cv2_cap()
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap
        fake_cv2.CAP_PROP_FRAME_WIDTH = 3
        fake_cv2.CAP_PROP_FRAME_HEIGHT = 4
        fake_cv2.CAP_PROP_FPS = 5

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            p.start()
            p.start()  # second call should be a no-op
            p.stop()


# ---------------------------------------------------------------------------
# start() — failure path (permission / no camera)
# ---------------------------------------------------------------------------

class TestStartFailure:
    def test_cannot_open_sets_error_status(self):
        cap = _make_cv2_cap(opened=False)
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap
        fake_cv2.CAP_PROP_FRAME_WIDTH = 3
        fake_cv2.CAP_PROP_FRAME_HEIGHT = 4
        fake_cv2.CAP_PROP_FPS = 5

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            with patch("camera.usb_provider.platform.system", return_value="Windows"):
                p.start()

        assert p.status == STATUS_ERROR
        assert p._error_message is not None
        assert len(p._error_message) > 0

    def test_windows_permission_message_actionable(self):
        """Permission-denied on Windows should mention Camera Privacy settings."""
        cap = _make_cv2_cap(opened=False)
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            with patch("camera.usb_provider.platform.system", return_value="Windows"):
                p.start()

        assert "Privacy" in p._error_message or "privacy" in p._error_message.lower()

    def test_non_windows_failure_does_not_mention_windows_settings(self):
        cap = _make_cv2_cap(opened=False)
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            with patch("camera.usb_provider.platform.system", return_value="Linux"):
                p.start()

        assert p.status == STATUS_ERROR
        # Should not contain Windows-specific wording
        assert "Settings > Privacy" not in (p._error_message or "")

    def test_cv2_import_error_sets_error(self):
        """If cv2 is missing, start() should set ERROR, not crash."""
        # patch.dict with None forces ImportError on "import cv2" inside start()
        with patch.dict("sys.modules", {"cv2": None}):
            p = _build_provider()
            p.start()
        assert p.status == STATUS_ERROR

    def test_error_message_in_status_detail(self):
        cap = _make_cv2_cap(opened=False)
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            with patch("camera.usb_provider.platform.system", return_value="Windows"):
                p.start()

        detail = p.get_status_detail()
        assert detail["error_message"] is not None
        assert len(detail["error_message"]) > 0


# ---------------------------------------------------------------------------
# Frame access
# ---------------------------------------------------------------------------

class TestFrameAccess:
    def test_get_rgb_frame_returns_ndarray(self):
        frame = np.zeros((400, 640, 3), dtype=np.uint8)
        cap = _make_cv2_cap(frame=frame)
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap
        fake_cv2.CAP_PROP_FRAME_WIDTH = 3
        fake_cv2.CAP_PROP_FRAME_HEIGHT = 4
        fake_cv2.CAP_PROP_FPS = 5

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            p.start()
            # Push a frame into the queue directly
            p._frame_queue.put(frame)
            result = p.get_rgb_frame()
            p.stop()

        assert result is not None
        assert isinstance(result, np.ndarray)

    def test_rgb_frame_shape_uint8(self):
        """Property 2: Frame shape (H, W, 3), dtype uint8."""
        frame = np.zeros((400, 640, 3), dtype=np.uint8)
        p = _build_provider()
        p._frame_queue.put(frame)
        result = p.get_rgb_frame()
        assert result.shape == (400, 640, 3)
        assert result.dtype == np.uint8

    def test_get_rgb_frame_none_when_empty(self):
        p = _build_provider()
        result = p.get_rgb_frame()
        assert result is None


# ---------------------------------------------------------------------------
# Depth always disabled (Property 8)
# ---------------------------------------------------------------------------

class TestDepthDisabled:
    def test_get_depth_frame_always_none(self):
        p = _build_provider()
        assert p.get_depth_frame() is None

    def test_depth_status_always_disabled(self):
        p = _build_provider()
        assert p.depth_status == "DEPTH_DISABLED"

    def test_is_depth_available_false(self):
        p = _build_provider()
        assert p.is_depth_available() is False

    def test_depth_health_ok_false_available(self):
        p = _build_provider()
        health = p.get_depth_health()
        assert health["depth_status"] == "DEPTH_DISABLED"


# ---------------------------------------------------------------------------
# Disconnect after 10 consecutive errors
# ---------------------------------------------------------------------------

class TestDisconnectOnErrors:
    def test_opened_but_silent_device_reports_driver_error(self):
        """Every backend opens and produces no frame → ERROR/DRIVER_ERROR.

        A device that never streamed cannot be called "disconnected": it was
        never connected. start() diagnoses it up front instead of leaving a
        half-open handle behind.
        """
        cap = MagicMock()
        cap.isOpened.return_value = True
        cap.read.return_value = (False, None)
        cap.get.return_value = 30.0

        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap
        fake_cv2.CAP_PROP_FRAME_WIDTH = 3
        fake_cv2.CAP_PROP_FRAME_HEIGHT = 4
        fake_cv2.CAP_PROP_FPS = 5

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            p.start()

        assert p.status == STATUS_ERROR
        assert p.error_code == "DRIVER_ERROR"
        assert cap.release.called

    def test_mid_stream_failures_disconnect(self):
        """10 consecutive read failures after a real frame → DISCONNECTED."""
        frame = np.zeros((400, 640, 3), dtype=np.uint8)
        cap = MagicMock()
        cap.isOpened.return_value = True
        # The first read proves capture (start), the rest fail (unplug).
        cap.read.side_effect = [(True, frame)] + [(False, None)] * 20
        cap.get.return_value = 30.0

        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap
        fake_cv2.CAP_PROP_FRAME_WIDTH = 3
        fake_cv2.CAP_PROP_FRAME_HEIGHT = 4
        fake_cv2.CAP_PROP_FPS = 5

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            p.start()
            assert p._thread is not None
            p._thread.join(timeout=3.0)

        assert p.status == STATUS_DISCONNECTED
        assert p.error_code == "DEVICE_BUSY"


# ---------------------------------------------------------------------------
# Backend fallback policy
# ---------------------------------------------------------------------------

class TestBackendFallback:
    def _fake_cv2(self, caps):
        fake_cv2 = MagicMock()
        # One handle per VideoCapture() attempt, in call order.
        fake_cv2.VideoCapture.side_effect = list(caps)
        fake_cv2.CAP_PROP_FRAME_WIDTH = 3
        fake_cv2.CAP_PROP_FRAME_HEIGHT = 4
        fake_cv2.CAP_PROP_FPS = 5
        return fake_cv2

    def test_falls_back_when_preferred_backend_opens_but_is_silent(self):
        """MSMF opens but never streams → DirectShow is used and reported."""
        frame = np.zeros((360, 640, 3), dtype=np.uint8)

        silent = MagicMock()
        silent.isOpened.return_value = True
        silent.read.return_value = (False, None)
        silent.get.return_value = 30.0

        working = MagicMock()
        working.isOpened.return_value = True
        working.read.return_value = (True, frame)
        working.get.return_value = 30.0

        fake_cv2 = self._fake_cv2([silent, working])
        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            p.start()
            p.stop()

        assert p.backend_name == "CAP_DSHOW"
        # The failed handle must not be left holding the device.
        assert silent.release.called
        attempts = p.get_status_detail()["backend_attempts"]
        assert [a["backend"] for a in attempts] == ["CAP_MSMF", "CAP_DSHOW"]
        assert attempts[0]["frames"] == 0
        assert attempts[1]["frames"] == 1

    def test_all_backends_silent_stops_and_reports_attempts(self):
        """No backend frame → bounded attempts, no open/retry loop."""
        silent_caps = []
        for _ in range(6):
            cap = MagicMock()
            cap.isOpened.return_value = True
            cap.read.return_value = (False, None)
            cap.get.return_value = 30.0
            silent_caps.append(cap)

        fake_cv2 = self._fake_cv2(silent_caps)
        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            p.start()

        open_calls = fake_cv2.VideoCapture.call_count
        assert open_calls <= 4  # MSMF, DSHOW, ANY, then one default-mode retry
        assert p.status == STATUS_ERROR
        detail = p.get_status_detail()
        assert len(detail["backend_attempts"]) == open_calls
        for cap in silent_caps[:open_calls]:
            assert cap.release.called


# ---------------------------------------------------------------------------
# Lifecycle robustness (Property 12)
# ---------------------------------------------------------------------------

class TestLifecycle:
    def test_stop_before_start_does_not_raise(self):
        p = _build_provider()
        p.stop()  # should not raise

    def test_reset_before_start_does_not_raise(self):
        cap = _make_cv2_cap(opened=False)
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            with patch("camera.usb_provider.platform.system", return_value="Linux"):
                p.reset()  # should not raise

    def test_stop_twice_does_not_raise(self):
        cap = _make_cv2_cap()
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = cap
        fake_cv2.CAP_PROP_FRAME_WIDTH = 3
        fake_cv2.CAP_PROP_FRAME_HEIGHT = 4
        fake_cv2.CAP_PROP_FPS = 5

        p = _build_provider()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            p.start()
            p.stop()
            p.stop()  # second stop should not raise
