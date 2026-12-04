"""
rgb.py

Handles RGB frame retrieval from the OAK-D Lite using DepthAI v3.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

# OAK-D runtime; optional so this module imports without DepthAI installed.
try:
    import depthai as dai
except ImportError:  # pragma: no cover - host without the OAK-D extras
    dai = None  # type: ignore[assignment]


class RGBCamera:
    """
    Handles retrieval of RGB frames from the OAK-D Lite.
    """

    def __init__(self) -> None:
        self.queue: Optional[dai.MessageQueue] = None

    def set_queue(self, queue: dai.MessageQueue) -> None:
        """Assign the RGB output queue from CameraManager."""
        self.queue = queue

    def get_frame(self) -> np.ndarray:
        """
        Retrieve the latest RGB frame as a NumPy array (BGR format).

        Note: queue.get() is blocking, so it waits for a frame.
        """
        if self.queue is None:
            raise RuntimeError("RGB output queue has not been initialized.")

        frame: dai.ImgFrame = self.queue.get()
        return frame.getCvFrame()

    def is_ready(self) -> bool:
        """Check whether the RGB stream is available."""
        return self.queue is not None