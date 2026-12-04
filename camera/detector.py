"""
camera/detector.py

Platform detection and USB camera enumeration.

CameraDetector.detect() returns a DetectionResult that describes:
  - the host OS (platform.system() value)
  - whether OAK-D is expected to work (True on Linux/Darwin, False on Windows)
  - which USB camera indices respond to cv2.VideoCapture

cv2 is imported lazily; if it is not installed the USB list is empty and
a warning is added to DetectionResult.warnings.
"""

import logging
import platform
from dataclasses import dataclass, field
from typing import List

logger = logging.getLogger(__name__)

# OAK-D DepthAI is supported on Linux and macOS.  Windows support is
# limited (USB 3 required, driver issues), so we default USB_ONLY on Windows.
_OAK_SUPPORTED_PLATFORMS = {"Linux", "Darwin"}

# How many indices to probe.  Indices 0-9 cover the realistic range of
# simultaneously-attached USB cameras on a workstation.
_USB_PROBE_MAX = 10


@dataclass
class DetectionResult:
    """
    Outcome of one platform + USB enumeration pass.

    platform     : str             — value of platform.system()
    oak_supported: bool            — True when DepthAI expected to work
    usb_cameras  : List[int]       — indices that opened with VideoCapture
    warnings     : List[str]       — human-readable warnings (e.g. cv2 absent)
    """
    platform: str
    oak_supported: bool
    usb_cameras: List[int] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class CameraDetector:
    """
    Detects available camera backends on the current host.

    Usage:
        result = CameraDetector().detect()
    """

    def detect(self) -> DetectionResult:
        """
        Run detection and return a DetectionResult.

        Side effects: logs at INFO level (OS name, OAK flag, USB indices).
        Never raises; failures become warnings in the result.
        """
        os_name = platform.system()
        oak_supported = os_name in _OAK_SUPPORTED_PLATFORMS

        logger.info(
            "[CameraDetector] OS=%s  OAK-D supported=%s",
            os_name,
            oak_supported,
        )

        usb_cameras, warnings = self._enumerate_usb()

        logger.info(
            "[CameraDetector] USB camera indices found: %s",
            usb_cameras if usb_cameras else "(none)",
        )

        return DetectionResult(
            platform=os_name,
            oak_supported=oak_supported,
            usb_cameras=usb_cameras,
            warnings=warnings,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _enumerate_usb():
        """
        Probe VideoCapture indices 0-9.

        Returns (usb_cameras: List[int], warnings: List[str]).
        """
        warnings: List[str] = []
        usb_cameras: List[int] = []

        try:
            import cv2  # noqa: PLC0415
        except ImportError:
            warnings.append(
                "cv2 (opencv-python) is not installed; USB camera enumeration skipped."
            )
            logger.warning("[CameraDetector] cv2 not installed — USB enumeration skipped")
            return usb_cameras, warnings

        for index in range(_USB_PROBE_MAX):
            cap = None
            try:
                cap = cv2.VideoCapture(index)
                if cap.isOpened():
                    usb_cameras.append(index)
            except Exception as exc:  # pragma: no cover — hardware-dependent
                warnings.append(f"VideoCapture({index}) probe raised: {exc}")
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:  # pragma: no cover
                        pass

        return usb_cameras, warnings
