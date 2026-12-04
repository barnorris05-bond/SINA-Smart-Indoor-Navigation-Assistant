"""
tests/hardware/test_usb_camera_live.py

Live USB camera tests — require physical hardware.

Run with:
    pytest tests/hardware/test_usb_camera_live.py -m hardware -v

These tests are marked NOT TESTED when no physical USB camera is present.
They are intentionally excluded from the standard CI matrix.
"""

import time

import numpy as np
import pytest

from camera.detector import CameraDetector, DetectionResult
from camera.subsystem import CameraSubsystem
from config.camera import CameraMode

pytestmark = pytest.mark.hardware


def _require_usb_camera() -> DetectionResult:
    """Skip the test if no USB camera is available on this machine."""
    result = CameraDetector().detect()
    if not result.usb_cameras:
        pytest.skip("No USB camera detected — hardware test NOT TESTED")
    return result


class TestUSBCameraLive:
    """Live capture tests against a real USB webcam."""

    def test_detection_finds_camera(self) -> None:
        """CameraDetector must report at least one USB camera."""
        result = _require_usb_camera()
        assert len(result.usb_cameras) >= 1
        assert result.usb_cameras[0] >= 0

    def test_subsystem_starts_and_connects(self) -> None:
        """CameraSubsystem in USB_ONLY mode must reach CONNECTED."""
        _require_usb_camera()
        cam = CameraSubsystem(mode=CameraMode.USB_ONLY)
        try:
            cam.start()
            assert cam.get_status() == "CONNECTED", (
                f"Expected CONNECTED, got {cam.get_status()}"
            )
            assert cam.active_backend == "usb"
        finally:
            cam.stop()

    def test_live_frame_is_valid(self) -> None:
        """get_rgb_frame() must return a non-black numpy array."""
        _require_usb_camera()
        cam = CameraSubsystem(mode=CameraMode.USB_ONLY)
        try:
            cam.start()
            # Allow 2 seconds for first frame
            frame = None
            deadline = time.monotonic() + 2.0
            while frame is None and time.monotonic() < deadline:
                frame = cam.get_rgb_frame()
                time.sleep(0.05)

            assert frame is not None, "No frame received within 2 seconds"
            assert isinstance(frame, np.ndarray), "Frame is not a numpy array"
            assert frame.ndim == 3, f"Expected 3-D array, got shape {frame.shape}"
            assert frame.shape[2] == 3, "Frame must be BGR (3 channels)"
            assert frame.sum() > 0, "Frame appears to be entirely black"
        finally:
            cam.stop()

    def test_fps_tracking(self) -> None:
        """FPS sliding window must be populated after 60 frames."""
        _require_usb_camera()
        cam = CameraSubsystem(mode=CameraMode.USB_ONLY)
        try:
            cam.start()
            deadline = time.monotonic() + 5.0
            frames = 0
            while frames < 60 and time.monotonic() < deadline:
                frame = cam.get_rgb_frame()
                if frame is not None:
                    frames += 1
                time.sleep(0.01)

            fps = cam.fps_capture
            if frames >= 30:
                assert fps is not None, "FPS should be available after 30+ frames"
                assert 1 <= fps <= 120, f"FPS {fps} is outside plausible range"
        finally:
            cam.stop()

    def test_reset_reconnects(self) -> None:
        """reset() must bring the camera back to CONNECTED."""
        _require_usb_camera()
        cam = CameraSubsystem(mode=CameraMode.USB_ONLY)
        try:
            cam.start()
            assert cam.get_status() == "CONNECTED"
            cam.reset()
            assert cam.get_status() == "CONNECTED", (
                f"After reset expected CONNECTED, got {cam.get_status()}"
            )
        finally:
            cam.stop()

    def test_depth_provider_is_null(self) -> None:
        """USB camera subsystem must expose a NullDepthProvider."""
        from depth.null_provider import NullDepthProvider
        _require_usb_camera()
        cam = CameraSubsystem(mode=CameraMode.USB_ONLY)
        try:
            cam.start()
            assert cam.depth_provider is not None
            assert isinstance(cam.depth_provider, NullDepthProvider)
            assert cam.is_depth_available() is False
        finally:
            cam.stop()
