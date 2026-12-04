"""
tests/unit/test_camera_detector.py

Unit tests for camera.detector.CameraDetector.
All tests mock cv2 and platform.system() so no real hardware is needed.
"""

from unittest.mock import MagicMock, patch

from camera.detector import CameraDetector, DetectionResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_cap(opened: bool) -> MagicMock:
    """Return a mock VideoCapture-like object."""
    cap = MagicMock()
    cap.isOpened.return_value = opened
    return cap


# ---------------------------------------------------------------------------
# Platform detection
# ---------------------------------------------------------------------------

class TestPlatformDetection:
    def test_windows_platform(self):
        with patch("camera.detector.platform.system", return_value="Windows"):
            with patch("camera.detector.CameraDetector._enumerate_usb", return_value=([], [])):
                result = CameraDetector().detect()
        assert result.platform == "Windows"

    def test_linux_platform(self):
        with patch("camera.detector.platform.system", return_value="Linux"):
            with patch("camera.detector.CameraDetector._enumerate_usb", return_value=([], [])):
                result = CameraDetector().detect()
        assert result.platform == "Linux"

    def test_darwin_platform(self):
        with patch("camera.detector.platform.system", return_value="Darwin"):
            with patch("camera.detector.CameraDetector._enumerate_usb", return_value=([], [])):
                result = CameraDetector().detect()
        assert result.platform == "Darwin"

    def test_platform_in_known_set(self):
        """Property 1: platform value is always a known OS identifier."""
        known = {"Windows", "Linux", "Darwin"}
        for os_name in known:
            with patch("camera.detector.platform.system", return_value=os_name):
                with patch("camera.detector.CameraDetector._enumerate_usb", return_value=([], [])):
                    result = CameraDetector().detect()
            assert result.platform in known


# ---------------------------------------------------------------------------
# OAK-D support flag
# ---------------------------------------------------------------------------

class TestOakSupport:
    def test_oak_false_on_windows(self):
        with patch("camera.detector.platform.system", return_value="Windows"):
            with patch("camera.detector.CameraDetector._enumerate_usb", return_value=([], [])):
                result = CameraDetector().detect()
        assert result.oak_supported is False

    def test_oak_true_on_linux(self):
        with patch("camera.detector.platform.system", return_value="Linux"):
            with patch("camera.detector.CameraDetector._enumerate_usb", return_value=([], [])):
                result = CameraDetector().detect()
        assert result.oak_supported is True

    def test_oak_true_on_darwin(self):
        with patch("camera.detector.platform.system", return_value="Darwin"):
            with patch("camera.detector.CameraDetector._enumerate_usb", return_value=([], [])):
                result = CameraDetector().detect()
        assert result.oak_supported is True


# ---------------------------------------------------------------------------
# USB enumeration
# ---------------------------------------------------------------------------

class TestUSBEnumeration:
    def test_usb_indices_returned(self):
        """Indices 0 and 2 open; 1, 3+ do not."""
        def _cap_factory(index):
            return _make_cap(opened=(index in {0, 2}))

        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.side_effect = _cap_factory

        with patch("camera.detector.platform.system", return_value="Linux"):
            with patch.dict("sys.modules", {"cv2": fake_cv2}):
                result = CameraDetector().detect()

        assert 0 in result.usb_cameras
        assert 2 in result.usb_cameras
        assert 1 not in result.usb_cameras

    def test_no_cameras_returns_empty_list(self):
        fake_cv2 = MagicMock()
        fake_cv2.VideoCapture.return_value = _make_cap(opened=False)

        with patch("camera.detector.platform.system", return_value="Windows"):
            with patch.dict("sys.modules", {"cv2": fake_cv2}):
                result = CameraDetector().detect()

        assert result.usb_cameras == []

    def test_cv2_missing_gives_warning(self):
        """When cv2 is not installed, usb_cameras is empty and warning added."""
        # patch.dict with None forces ImportError when "import cv2" executes
        # inside _enumerate_usb, even if cv2 was previously cached.
        with patch.dict("sys.modules", {"cv2": None}):
            with patch("camera.detector.platform.system", return_value="Windows"):
                result = CameraDetector().detect()

        assert result.usb_cameras == []
        assert any("cv2" in w for w in result.warnings)

    def test_detection_result_structure(self):
        """Property 9: DetectionResult always has required fields with correct types."""
        with patch("camera.detector.platform.system", return_value="Linux"):
            with patch("camera.detector.CameraDetector._enumerate_usb", return_value=([0], [])):
                result = CameraDetector().detect()

        assert isinstance(result, DetectionResult)
        assert isinstance(result.platform, str)
        assert isinstance(result.oak_supported, bool)
        assert isinstance(result.usb_cameras, list)
        assert isinstance(result.warnings, list)
        assert all(isinstance(i, int) for i in result.usb_cameras)
