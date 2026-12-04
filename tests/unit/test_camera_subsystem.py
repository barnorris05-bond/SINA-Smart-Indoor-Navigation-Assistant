"""
tests/unit/test_camera_subsystem.py

Unit tests for camera.subsystem.CameraSubsystem.
Mocks CameraDetector and both backends so no hardware is needed.
"""

import time
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from camera.detector import DetectionResult
from camera.subsystem import (
    STATUS_CONNECTED,
    STATUS_DISCONNECTED,
    STATUS_ERROR,
    CameraSubsystem,
)
from camera.usb_provider import USBCameraProvider
from config.camera import CameraMode
from depth.null_provider import NullDepthProvider


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _detection(platform="Linux", oak=True, usb=None):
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


def _mock_oak_backend():
    from camera.camera_manager import (
        STATUS_CONNECTED as OAK_CONNECTED,
        DEPTH_DISABLED as OAK_DEPTH_DISABLED,
    )
    backend = MagicMock()
    backend.status = OAK_CONNECTED
    backend.depth_status = OAK_DEPTH_DISABLED
    backend.get_rgb_frame.return_value = np.zeros((400, 640, 3), dtype=np.uint8)
    backend.get_depth_frame.return_value = None
    backend.is_depth_available.return_value = False
    backend.get_depth_health.return_value = {"depth_status": OAK_DEPTH_DISABLED}
    backend.is_connected.return_value = True
    backend.get_status.return_value = OAK_CONNECTED
    return backend


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------

class TestConstruction:
    def test_valid_device_index(self):
        s = CameraSubsystem(device_index=0)
        assert s is not None

    def test_index_9_valid(self):
        s = CameraSubsystem(device_index=9)
        assert s is not None

    def test_negative_device_index_raises(self):
        with pytest.raises(ValueError):
            CameraSubsystem(device_index=-1)

    def test_device_index_10_raises(self):
        with pytest.raises(ValueError):
            CameraSubsystem(device_index=10)

    def test_initial_backend_none(self):
        s = CameraSubsystem()
        assert s.active_backend == "none"


# ---------------------------------------------------------------------------
# AUTO mode — USB fallback on Windows
# ---------------------------------------------------------------------------

class TestAutoModeWindows:
    def test_auto_selects_usb_on_windows(self):
        detection = _detection(platform="Windows", oak=False, usb=[0])
        usb_backend = _mock_usb_backend()

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                s = CameraSubsystem(mode=CameraMode.AUTO)
                s.start()

        assert s.active_backend == "usb"

    def test_auto_usb_null_depth_provider(self):
        detection = _detection(platform="Windows", oak=False, usb=[0])
        usb_backend = _mock_usb_backend()

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                s = CameraSubsystem(mode=CameraMode.AUTO)
                s.start()

        assert isinstance(s.depth_provider, NullDepthProvider)


# ---------------------------------------------------------------------------
# AUTO mode — OAK on Linux
# ---------------------------------------------------------------------------

class TestAutoModeLinux:
    def test_auto_prefers_oak_on_linux(self):
        detection = _detection(platform="Linux", oak=True, usb=[0])
        oak_backend = _mock_oak_backend()

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.CameraSubsystem._build_oak_backend", return_value=oak_backend):
                s = CameraSubsystem(mode=CameraMode.AUTO)
                s.start()

        assert s.active_backend == "oak"

    def test_auto_falls_back_to_usb_when_oak_fails(self):
        detection = _detection(platform="Linux", oak=True, usb=[0])
        usb_backend = _mock_usb_backend()

        def fail_oak(self_inner):
            raise RuntimeError("OAK not found")

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch.object(CameraSubsystem, "_build_oak_backend", fail_oak):
                with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                    s = CameraSubsystem(mode=CameraMode.AUTO)
                    s.start()

        assert s.active_backend == "usb"


# ---------------------------------------------------------------------------
# OAK_ONLY mode
# ---------------------------------------------------------------------------

class TestOakOnlyMode:
    def test_oak_only_raises_on_windows(self):
        detection = _detection(platform="Windows", oak=False)

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            s = CameraSubsystem(mode=CameraMode.OAK_ONLY)
            with pytest.raises(RuntimeError, match="OAK_ONLY"):
                s.start()


# ---------------------------------------------------------------------------
# USB_ONLY mode
# ---------------------------------------------------------------------------

class TestUsbOnlyMode:
    def test_usb_only_raises_when_no_cameras(self):
        detection = _detection(usb=[])

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            s = CameraSubsystem(mode=CameraMode.USB_ONLY)
            with pytest.raises(RuntimeError, match="USB_ONLY"):
                s.start()

    def test_usb_only_succeeds_when_camera_present(self):
        detection = _detection(platform="Windows", oak=False, usb=[0])
        usb_backend = _mock_usb_backend()

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                s = CameraSubsystem(mode=CameraMode.USB_ONLY)
                s.start()

        assert s.active_backend == "usb"


# ---------------------------------------------------------------------------
# Interface consistency (Property 3)
# ---------------------------------------------------------------------------

class TestInterfaceConsistency:
    def _started_subsystem(self):
        detection = _detection(platform="Windows", oak=False, usb=[0])
        usb_backend = _mock_usb_backend()

        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.USBCameraProvider", return_value=usb_backend):
                s = CameraSubsystem(mode=CameraMode.AUTO)
                s.start()
        return s

    def test_has_start_stop_reset(self):
        s = CameraSubsystem()
        assert callable(s.start)
        assert callable(s.stop)
        assert callable(s.reset)

    def test_has_get_rgb_depth_frame(self):
        s = CameraSubsystem()
        assert callable(s.get_rgb_frame)
        assert callable(s.get_depth_frame)

    def test_active_backend_one_of_valid_values(self):
        """Property 10: only one backend active at a time."""
        s = self._started_subsystem()
        assert s.active_backend in {"oak", "usb", "none"}

    def test_status_valid_values(self):
        """Property 5: status enum validity."""
        s = self._started_subsystem()
        assert s.get_status() in {STATUS_CONNECTED, STATUS_DISCONNECTED, STATUS_ERROR}

    def test_depth_status_valid_values(self):
        """Property 6: depth status enum validity."""
        valid = {"DEPTH_OK", "DEPTH_DISABLED", "DEPTH_STALE", "DEPTH_WARMING_UP"}
        s = self._started_subsystem()
        assert s.depth_status in valid

    def test_available_devices_is_list(self):
        s = self._started_subsystem()
        assert isinstance(s.available_devices, list)

    def test_get_status_detail_has_required_keys(self):
        s = self._started_subsystem()
        detail = s.get_status_detail()
        for key in ("status", "backend", "depth_status", "retry_count", "last_error"):
            assert key in detail


# ---------------------------------------------------------------------------
# Fallback frame while DISCONNECTED
# ---------------------------------------------------------------------------

class TestNoStaleFrame:
    def test_no_synthesized_frame(self):
        """No fallback image is invented when there is nothing live."""
        s = CameraSubsystem()
        assert s.get_rgb_frame() is None

    def test_latest_frame_none_without_frames(self):
        s = CameraSubsystem()
        assert s.latest_frame() is None


# ---------------------------------------------------------------------------
# FPS tracking
# ---------------------------------------------------------------------------

class TestFpsTracking:
    def test_fps_none_before_frames(self):
        s = CameraSubsystem()
        assert s.fps_capture is None

    def test_fps_computed_after_frames(self):
        s = CameraSubsystem()
        now = time.monotonic()
        for i in range(31):
            s._frame_timestamps.append(now + i * (1 / 30.0))
        fps = s.fps_capture
        assert fps is not None
        assert 25 < fps < 35  # ~30 fps


# ---------------------------------------------------------------------------
# Config validation (Property 15)
# ---------------------------------------------------------------------------

class TestConfigValidation:
    def test_invalid_device_index_at_construction(self):
        with pytest.raises(ValueError):
            CameraSubsystem(device_index=100)


# ---------------------------------------------------------------------------
# Status detail — capture backend reporting (Windows acceptance)
# ---------------------------------------------------------------------------

class TestStatusDetailReportsCaptureBackend:
    def _started(self):
        detection = _detection(platform="Windows", oak=False, usb=[0])
        backend = _mock_usb_backend()
        backend.backend_name = "CAP_DSHOW"
        backend.resolution = (640, 360)
        backend.negotiated_fps = 30.0
        backend.backend_attempts = [
            {"backend": "CAP_MSMF", "opened": True, "frames": 0, "error": "no frame"},
            {"backend": "CAP_DSHOW", "opened": True, "frames": 1, "error": None},
        ]
        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.USBCameraProvider", return_value=backend):
                s = CameraSubsystem(mode=CameraMode.AUTO)
                s.start()
        return s

    def test_reports_backend_that_delivered_frames(self):
        detail = self._started().get_status_detail()
        assert detail["backend_name"] == "CAP_DSHOW"
        assert detail["resolution"] == [640, 360]
        assert detail["negotiated_fps"] == 30.0

    def test_reports_every_backend_attempt(self):
        """A fallback must be visible, not silent."""
        detail = self._started().get_status_detail()
        attempts = detail["backend_attempts"]
        assert [a["backend"] for a in attempts] == ["CAP_MSMF", "CAP_DSHOW"]
        assert attempts[0]["frames"] == 0
        assert attempts[1]["frames"] == 1

    def test_never_reports_a_backend_it_did_not_use(self):
        """No backend name means no claim: the field stays None."""
        detection = _detection(platform="Windows", oak=False, usb=[0])
        backend = _mock_usb_backend()
        backend.backend_name = None
        with patch("camera.subsystem.CameraDetector") as MockDetector:
            MockDetector.return_value.detect.return_value = detection
            with patch("camera.subsystem.USBCameraProvider", return_value=backend):
                s = CameraSubsystem(mode=CameraMode.AUTO)
                s.start()
        detail = s.get_status_detail()
        assert detail["backend_name"] is None
        assert detail["resolution"] is None
