"""
depth/null_provider.py

NullDepthProvider — a no-op DepthProvider for RGB-only camera modes.

When CameraSubsystem is running in USB_ONLY mode (or AUTO fell back to
USB because OAK-D is unavailable), the navigation pipeline still needs
a DepthProvider instance.  NullDepthProvider fulfils the DepthProvider
ABC without any hardware, returning UNAVAILABLE on every query.

Design contract:
- get_measurement() never raises; always returns UNAVAILABLE.
- health() reports ok=True with a note explaining the mode.
- start() and stop() are no-ops.
"""

import time
from typing import Optional

from depth.provider import (
    BBox,
    DepthMeasurement,
    DepthProvider,
    DistanceProvenance,
    FrameShape,
)


class NullDepthProvider(DepthProvider):
    """
    Depth provider that always reports UNAVAILABLE.

    Used when the active camera backend is a USB webcam and no stereo
    depth is available.  The navigation pipeline uses spatial/motion
    fallback strategies when depth is UNAVAILABLE, so it degrades
    gracefully rather than crashing.
    """

    @property
    def name(self) -> str:
        return "null_depth"

    def start(self) -> None:
        """No-op — no resources to acquire."""

    def stop(self) -> None:
        """No-op — no resources to release."""

    def get_measurement(
        self,
        bbox: BBox,
        frame_shape: FrameShape,
        label: Optional[str] = None,
        now: Optional[float] = None,
    ) -> DepthMeasurement:
        """Always return UNAVAILABLE — no stereo depth in USB-only mode."""
        return DepthMeasurement(
            distance_m=None,
            provenance=DistanceProvenance.UNAVAILABLE,
            source="null_depth",
            reason="rgb_only_mode",
            timestamp=now if now is not None else time.time(),
        )

    def health(self) -> dict:
        return {
            "provider": "null_depth",
            "ok": True,
            "note": "RGB-only mode — no depth hardware available",
        }
