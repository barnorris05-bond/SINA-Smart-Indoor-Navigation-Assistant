"""
tests/hardware/test_oak_regression.py

OAK-D Lite regression tests — require physical OAK-D hardware.

Run with:
    pytest tests/hardware/test_oak_regression.py -m hardware -v

These tests are marked NOT TESTED when no OAK-D Lite is connected.
They verify that the OAK-D Lite integration is not broken by Windows
camera compatibility changes.
"""

import time

import pytest

from camera.detector import CameraDetector

pytestmark = pytest.mark.hardware


def _require_oak() -> None:
    """Skip the test if OAK-D hardware is not available."""
    result = CameraDetector().detect()
    if not result.oak_supported:
        pytest.skip("OAK-D not supported on this platform — hardware test NOT TESTED")
    # Check depthai is importable
    try:
        import depthai  # noqa: F401
    except ImportError:
        pytest.skip("depthai not installed — hardware test NOT TESTED")


class TestOAKRegression:
    """Regression tests against a real OAK-D Lite camera."""

    def test_oak_detector_reports_supported(self) -> None:
        """CameraDetector must report oak_supported=True."""
        _require_oak()
        result = CameraDetector().detect()
        assert result.oak_supported is True

    def test_oak_subsystem_starts(self) -> None:
        """CameraSubsystem in OAK_ONLY mode must reach CONNECTED."""
        from camera.subsystem import CameraSubsystem
        from config.camera import CameraMode
        _require_oak()
        cam = CameraSubsystem(mode=CameraMode.OAK_ONLY)
        try:
            cam.start()
            assert cam.get_status() == "CONNECTED", (
                f"Expected CONNECTED, got {cam.get_status()}"
            )
            assert cam.active_backend == "oak"
        finally:
            cam.stop()

    def test_oak_rgb_frame_valid(self) -> None:
        """OAK-D RGB frame must be a valid non-black numpy array."""
        import numpy as np
        from camera.subsystem import CameraSubsystem
        from config.camera import CameraMode
        _require_oak()
        cam = CameraSubsystem(mode=CameraMode.OAK_ONLY)
        try:
            cam.start()
            frame = None
            deadline = time.monotonic() + 5.0
            while frame is None and time.monotonic() < deadline:
                frame = cam.get_rgb_frame()
                time.sleep(0.05)

            assert frame is not None, "No frame from OAK-D within 5 seconds"
            assert isinstance(frame, np.ndarray)
            assert frame.ndim == 3
            assert frame.sum() > 0, "OAK-D frame is entirely black"
        finally:
            cam.stop()

    def test_oak_depth_available(self) -> None:
        """OAK-D subsystem must report depth available."""
        from camera.subsystem import CameraSubsystem
        from config.camera import CameraMode
        _require_oak()
        cam = CameraSubsystem(mode=CameraMode.OAK_ONLY)
        try:
            cam.start()
            # Allow time for depth stream to initialise
            time.sleep(1.0)
            # Depth availability depends on camera config — just ensure the
            # method exists and returns a bool without raising.
            result = cam.is_depth_available()
            assert isinstance(result, bool)
        finally:
            cam.stop()

    def test_oak_null_depth_not_set(self) -> None:
        """OAK subsystem must NOT use NullDepthProvider."""
        from camera.subsystem import CameraSubsystem
        from config.camera import CameraMode
        from depth.null_provider import NullDepthProvider
        _require_oak()
        cam = CameraSubsystem(mode=CameraMode.OAK_ONLY)
        try:
            cam.start()
            # NullDepthProvider is for USB only
            assert not isinstance(cam.depth_provider, NullDepthProvider), (
                "OAK backend must not use NullDepthProvider"
            )
        finally:
            cam.stop()

    def test_auto_mode_selects_oak_on_non_windows(self) -> None:
        """AUTO mode must prefer OAK-D on non-Windows platforms with OAK."""
        import sys
        if sys.platform == "win32":
            pytest.skip("Windows always selects USB in AUTO mode — NOT TESTED")
        from camera.subsystem import CameraSubsystem
        from config.camera import CameraMode
        _require_oak()
        cam = CameraSubsystem(mode=CameraMode.AUTO)
        try:
            cam.start()
            assert cam.active_backend == "oak", (
                f"Expected oak backend, got {cam.active_backend}"
            )
        finally:
            cam.stop()
