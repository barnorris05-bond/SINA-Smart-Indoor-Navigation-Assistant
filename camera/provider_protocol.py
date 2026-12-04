"""
camera/provider_protocol.py

Structural Protocol defining the shared interface between CameraManager
(OAK-D) and CameraSubsystem/USBCameraProvider (USB webcam).

Nothing in this module imports DepthAI or cv2: it is importable in any
environment.  Implementations (CameraManager, USBCameraProvider,
CameraSubsystem) satisfy this protocol structurally — no inheritance
required.

depth/provider_factory.py uses this protocol as the Union type for its
camera_manager parameter, enabling it to accept either CameraManager or
CameraSubsystem without modification of either concrete class.
"""

from typing import Optional, Protocol, runtime_checkable

import numpy as np


@runtime_checkable
class CameraProviderProtocol(Protocol):
    """
    Minimal shared contract for all camera backends.

    CameraManager, USBCameraProvider, and CameraSubsystem all satisfy
    this protocol structurally.  Code that only needs RGB frames (the
    navigation pipeline, the IPC bridge) should depend on this Protocol,
    not on a concrete class.
    """

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Acquire hardware resources and begin streaming."""
        ...

    def stop(self) -> None:
        """Release hardware resources."""
        ...

    def reset(self) -> None:
        """Stop then re-open (reconnect) the capture handle."""
        ...

    # ------------------------------------------------------------------
    # Frame access
    # ------------------------------------------------------------------

    def get_rgb_frame(self) -> Optional[np.ndarray]:
        """
        Latest BGR888 frame as an ndarray of shape (H, W, 3), or None
        if no frame is available yet.
        """
        ...

    def get_depth_frame(self) -> Optional[np.ndarray]:
        """
        Latest depth frame as (H, W) uint16 millimetres, or None.
        Always None for USB-only backends.
        """
        ...

    # ------------------------------------------------------------------
    # Depth status
    # ------------------------------------------------------------------

    def is_depth_available(self) -> bool:
        """True when usable depth frames are currently flowing."""
        ...

    def get_depth_health(self) -> dict:
        """Structured health snapshot for logging / UI."""
        ...

    # ------------------------------------------------------------------
    # Connection status
    # ------------------------------------------------------------------

    def is_connected(self) -> bool:
        """True when the backend is in CONNECTED state."""
        ...

    def get_status(self) -> str:
        """Return the current status string (e.g. CONNECTED/DISCONNECTED/ERROR)."""
        ...

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def depth_status(self) -> str:
        """
        Current depth sub-status string.
        OAK: DEPTH_OK | DEPTH_WARMING_UP | DEPTH_DISABLED | DEPTH_STALE
        USB: always DEPTH_DISABLED
        """
        ...
