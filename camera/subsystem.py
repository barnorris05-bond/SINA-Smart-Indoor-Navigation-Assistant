"""
camera/subsystem.py

CameraSubsystem — unified camera abstraction with automatic backend
selection, fallback, and auto-reconnect.

Backend selection (CameraMode):
  AUTO      — try CameraManager (OAK) on oak_supported platforms; fall back
              to USBCameraProvider on failure.  On Windows AUTO always starts
              with USB because oak_supported=False.
  OAK_ONLY  — raise RuntimeError if OAK unavailable.
  USB_ONLY  — raise RuntimeError if no USB cameras detected (strict mode).

Auto-reconnect:
  On DISCONNECTED: wait 5 s, retry up to 3 times, then ERROR.
  Exposes retry_count and last_error in get_status().

FPS tracking:
  30-frame sliding window for fps_capture.

Depth:
  OAK backend — delegates to CameraManager (may have real stereo).
  USB backend — wires NullDepthProvider; depth_status always DEPTH_DISABLED.

Staleness (important):
  A disconnected or frozen camera NEVER replays its last frame. get_rgb_frame()
  returns None in that state so the perception pipeline cannot turn an old
  scene into a live navigation decision. The most recent frame is still
  available to read-only consumers (the HUD frame stream) through
  latest_frame(), which applies its own age limit.
"""

import logging
import threading
import time
from collections import deque
from typing import List, Optional

import numpy as np

from camera import errors as camera_errors
from camera.detector import CameraDetector, DetectionResult
from camera.usb_provider import (
    STATUS_CONNECTED,
    STATUS_CONNECTING,
    STATUS_DISCONNECTED,
    STATUS_ERROR,
    USBCameraProvider,
)
from config.camera import CameraMode, USB_DEVICE_INDEX
from depth.null_provider import NullDepthProvider

logger = logging.getLogger(__name__)

# Reconnect policy
_RETRY_WAIT_S = 5.0
_MAX_RETRIES = 3

# FPS sliding window
_FPS_WINDOW = 30

# Depth status constant for OAK mode where no depth is configured
DEPTH_DISABLED = "DEPTH_DISABLED"

# A backend that reports CONNECTED but delivers no frame for this long is
# treated as disconnected: "frames stopped" and "device unplugged" look the
# same to the pipeline and both must stop production.
_FRAME_STALL_S = 2.0


class CameraSubsystem:
    """
    Single camera entry point for the engine and the IPC bridge.

    Instantiate with a CameraMode (default AUTO) and call start().
    All frame access and status queries delegate to the active backend.

    strict=True (default) preserves the original contract: USB_ONLY without a
    camera raises. strict=False is for the long-running application, which
    must stay alive, report the failure, and recover when a camera appears.
    """

    def __init__(
        self,
        mode: CameraMode = CameraMode.AUTO,
        device_index: int = USB_DEVICE_INDEX,
        strict: bool = True,
    ) -> None:
        if not (0 <= device_index <= 9):
            raise ValueError(f"device_index must be 0-9, got {device_index!r}")

        self._mode = mode
        self._device_index = device_index
        self._strict = bool(strict)

        self._backend = None           # CameraManager or USBCameraProvider
        self._backend_type: str = "none"   # "oak" | "usb" | "none"
        self._detection: Optional[DetectionResult] = None

        # NullDepthProvider when USB backend is active.
        self._null_depth: Optional[NullDepthProvider] = None

        # Auto-reconnect state
        self._retry_count: int = 0
        self._last_error: Optional[str] = None
        self._error_code: Optional[str] = None
        self._reconnect_thread: Optional[threading.Thread] = None
        self._reconnect_stop = threading.Event()

        # FPS tracking
        self._frame_timestamps: deque = deque(maxlen=_FPS_WINDOW)

        # Most recent frame + when it arrived (monotonic). Never handed to the
        # pipeline once stale.
        self._last_valid_frame: Optional[np.ndarray] = None
        self._last_frame_at: float = 0.0

        # Serializes lifecycle transitions (pipeline thread vs. IPC thread).
        self._lifecycle_lock = threading.RLock()

        self._status: str = STATUS_DISCONNECTED

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def mode(self) -> CameraMode:
        return self._mode

    @property
    def device_index(self) -> int:
        return self._device_index

    @property
    def active_backend(self) -> str:
        """'oak' | 'usb' | 'none'"""
        return self._backend_type

    @property
    def depth_status(self) -> str:
        if self._backend is None:
            return DEPTH_DISABLED
        return getattr(self._backend, "depth_status", DEPTH_DISABLED)

    @property
    def available_devices(self) -> List[int]:
        """USB camera indices from the last detection pass."""
        if self._detection is None:
            return []
        return list(self._detection.usb_cameras)

    @property
    def depth_provider(self) -> Optional[NullDepthProvider]:
        """NullDepthProvider when USB backend active, None otherwise."""
        return self._null_depth

    @property
    def error_code(self) -> Optional[str]:
        return self._error_code

    @property
    def error_hint(self) -> Optional[str]:
        if self._error_code:
            return camera_errors.explain(
                self._error_code, index=self._device_index
            )
        return None

    @property
    def fps_capture(self) -> Optional[float]:
        """Capture FPS over the last 30-frame sliding window, or None."""
        ts = list(self._frame_timestamps)
        if len(ts) < 2:
            return None
        elapsed = ts[-1] - ts[0]
        if elapsed <= 0:
            return None
        return (len(ts) - 1) / elapsed

    @property
    def retry_count(self) -> int:
        return self._retry_count

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    @property
    def last_frame_age_s(self) -> Optional[float]:
        if self._last_frame_at <= 0.0:
            return None
        return max(0.0, time.monotonic() - self._last_frame_at)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Select and start the appropriate backend."""
        with self._lifecycle_lock:
            if self._status == STATUS_CONNECTED and self._backend is not None:
                logger.info("[CameraSubsystem] Already started (%s)", self._backend_type)
                return
            if self._reconnect_thread is None or not self._reconnect_thread.is_alive():
                self._reconnect_stop.clear()

            self._status = STATUS_CONNECTING
            self._detection = CameraDetector().detect()
            backend = self._select_backend(self._detection)
            self._backend = backend
            try:
                backend.start()
            except Exception as exc:
                # AUTO promises a fallback, so a failing OAK start must not be
                # fatal when a USB camera is available.
                if (
                    self._mode == CameraMode.AUTO
                    and self._backend_type == "oak"
                    and self._detection is not None
                    and self._detection.usb_cameras
                ):
                    logger.warning(
                        "[CameraSubsystem] AUTO: OAK start failed (%s); "
                        "falling back to USB",
                        exc,
                    )
                    self._last_error = str(exc)
                    self._backend = self._build_usb_backend()
                    self._backend.start()
                    backend = self._backend
                else:
                    self._record_failure(
                        camera_errors.UNKNOWN_ERROR,
                        f"Camera backend failed to start: {exc}",
                    )
                    raise
            self._update_status_from_backend()
            logger.info(
                "[CameraSubsystem] Started with backend=%s status=%s",
                self._backend_type,
                self._status,
            )

            if self._status == STATUS_ERROR and not self._strict:
                # Stay alive and keep trying: a camera plugged in later (or a
                # permission restored by the user) must recover without a
                # restart.
                self._start_reconnect()

    def stop(self) -> None:
        """Stop the active backend and any reconnect thread."""
        with self._lifecycle_lock:
            self._reconnect_stop.set()
            thread = self._reconnect_thread
            if thread is not None:
                thread.join(timeout=10.0)
                self._reconnect_thread = None
            if self._backend is not None:
                try:
                    self._backend.stop()
                except Exception as exc:  # pragma: no cover
                    logger.warning("[CameraSubsystem] stop() raised: %s", exc)
            self._status = STATUS_DISCONNECTED
            self._last_valid_frame = None
            self._last_frame_at = 0.0
            self._frame_timestamps.clear()
            logger.info("[CameraSubsystem] Stopped")

    def reset(self) -> None:
        """Stop then restart, re-running device discovery."""
        logger.info("[CameraSubsystem] Resetting")
        with self._lifecycle_lock:
            self.stop()
            self._reconnect_stop.clear()
            self._retry_count = 0
            self._last_error = None
            self._error_code = None
            self.start()

    def reconfigure(
        self,
        mode: Optional[CameraMode] = None,
        device_index: Optional[int] = None,
    ) -> None:
        """
        Change the backend mode and/or USB device index, then restart.

        This is the one path that mutates the configuration; it always goes
        through stop()/start() so no capture thread is leaked.
        """
        if device_index is not None and not (0 <= int(device_index) <= 9):
            raise ValueError(f"device_index must be 0-9, got {device_index!r}")
        with self._lifecycle_lock:
            if mode is not None:
                self._mode = mode
            if device_index is not None:
                self._device_index = int(device_index)
            logger.info(
                "[CameraSubsystem] Reconfiguring mode=%s index=%d",
                self._mode.value, self._device_index,
            )
            self.stop()
            self._reconnect_stop.clear()
            self._retry_count = 0
            self._last_error = None
            self._error_code = None
            self.start()

    # ------------------------------------------------------------------
    # Frame access
    # ------------------------------------------------------------------

    def get_rgb_frame(self) -> Optional[np.ndarray]:
        """
        Return the latest live BGR888 frame, or None when there is no live
        frame to give.

        Returning None while disconnected is deliberate: replaying the last
        image would make a frozen scene look live and let the navigation
        layer keep issuing confident decisions from stale pixels.
        """
        backend = self._backend
        if backend is None:
            return None

        frame = backend.get_rgb_frame()

        if frame is not None:
            self._last_valid_frame = frame
            self._last_frame_at = time.monotonic()
            self._frame_timestamps.append(self._last_frame_at)
            if self._status != STATUS_CONNECTED:
                # A frame arrived: the backend recovered.
                self._status = STATUS_CONNECTED
                self._retry_count = 0
            return frame

        # No frame this pass — decide whether the backend is still healthy.
        backend_status = getattr(backend, "status", STATUS_CONNECTED)
        if isinstance(backend_status, str) and backend_status == STATUS_ERROR:
            self._status = STATUS_ERROR
            if self._error_code is None:
                self._capture_backend_error(backend)
            return None

        stalled = (
            self._last_frame_at > 0.0
            and (time.monotonic() - self._last_frame_at) > _FRAME_STALL_S
        )
        backend_down = isinstance(backend_status, str) and backend_status == STATUS_DISCONNECTED

        if self._status == STATUS_CONNECTED and (backend_down or stalled):
            self._status = STATUS_DISCONNECTED
            self._error_code = self._error_code or camera_errors.DEVICE_BUSY
            self._last_error = (
                "Camera stopped delivering frames"
                if stalled and not backend_down
                else "Camera disconnected"
            )
            logger.warning("[CameraSubsystem] Backend went DISCONNECTED")
            self._start_reconnect()

        return None

    def latest_frame(self, max_age_s: float = 1.0) -> Optional[np.ndarray]:
        """
        Most recent frame for read-only consumers (HUD frame stream).

        Returns None unless the camera is CONNECTED and the frame is younger
        than max_age_s, so a preview never shows a frozen scene as live.
        """
        if self._status != STATUS_CONNECTED or self._last_valid_frame is None:
            return None
        age = self.last_frame_age_s
        if age is None or age > max_age_s:
            return None
        return self._last_valid_frame

    def get_depth_frame(self) -> Optional[np.ndarray]:
        if self._backend is None:
            return None
        return self._backend.get_depth_frame()

    # ------------------------------------------------------------------
    # Status / health
    # ------------------------------------------------------------------

    def is_depth_available(self) -> bool:
        if self._backend is None:
            return False
        return self._backend.is_depth_available()

    def get_depth_health(self) -> dict:
        if self._backend is None:
            return {"depth_status": DEPTH_DISABLED, "frame_count": 0}
        return self._backend.get_depth_health()

    def is_connected(self) -> bool:
        return self._status == STATUS_CONNECTED

    def get_status(self) -> str:
        return self._status

    def get_status_detail(self) -> dict:
        """Extended status dict exposed by IPC bridge /status endpoint."""
        backend = self._backend
        resolution = getattr(backend, "resolution", None)
        return {
            "status": self._status,
            "backend": self._backend_type,
            "mode": self._mode.value,
            "device_index": self._device_index,
            "depth_status": self.depth_status,
            "retry_count": self._retry_count,
            "last_error": self._last_error,
            "error_code": self._error_code,
            "error_hint": self.error_hint,
            "fps_capture": self.fps_capture,
            "available_devices": self.available_devices,
            "last_frame_age_s": self.last_frame_age_s,
            # Which capture backend actually delivered frames, and at what
            # mode. Reported, never assumed: a fallback is visible here.
            "backend_name": getattr(backend, "backend_name", None),
            "resolution": list(resolution) if resolution else None,
            "negotiated_fps": getattr(backend, "negotiated_fps", None),
            "backend_attempts": getattr(backend, "backend_attempts", None) or [],
            "last_frame_at": self._last_frame_at or None,
        }

    # ------------------------------------------------------------------
    # Private — backend selection
    # ------------------------------------------------------------------

    def _select_backend(self, detection: DetectionResult):
        """Return the appropriate backend instance for the configured mode."""
        mode = self._mode

        if mode == CameraMode.OAK_ONLY:
            if not detection.oak_supported:
                raise RuntimeError(
                    f"CameraMode.OAK_ONLY requested but OAK-D is not supported "
                    f"on this platform ({detection.platform})."
                )
            return self._build_oak_backend()

        if mode == CameraMode.USB_ONLY:
            if not detection.usb_cameras:
                if self._strict:
                    raise RuntimeError(
                        "CameraMode.USB_ONLY requested but no USB cameras were detected."
                    )
                self._error_code = camera_errors.DEVICE_NOT_FOUND
                self._last_error = (
                    f"No camera found at index {self._device_index}; waiting for one."
                )
            return self._build_usb_backend()

        # AUTO
        if detection.oak_supported:
            try:
                backend = self._build_oak_backend()
                self._backend_type = "oak"
                self._null_depth = None
                logger.info("[CameraSubsystem] AUTO: selected OAK backend")
                return backend
            except Exception as exc:
                logger.warning(
                    "[CameraSubsystem] AUTO: OAK backend failed (%s); "
                    "falling back to USB",
                    exc,
                )
                self._last_error = str(exc)

        # AUTO fallback or Windows (oak_supported=False)
        if detection.usb_cameras:
            logger.info("[CameraSubsystem] AUTO: selected USB backend")
            return self._build_usb_backend()

        # No cameras at all — the USB provider reports its own failure and the
        # reconnect loop keeps looking for a device.
        logger.warning("[CameraSubsystem] AUTO: no cameras detected; running stub")
        self._error_code = self._error_code or camera_errors.DEVICE_NOT_FOUND
        return self._build_usb_backend()

    def _build_oak_backend(self):
        """Import CameraManager lazily (requires DepthAI)."""
        from camera.camera_manager import CameraManager  # noqa: PLC0415
        self._backend_type = "oak"
        self._null_depth = None
        return CameraManager()

    def _build_usb_backend(self):
        self._backend_type = "usb"
        self._null_depth = NullDepthProvider()
        provider = USBCameraProvider(device_index=self._device_index)
        if self._detection is not None:
            # Lets the provider separate "no such device" from "device exists
            # but cannot be opened".
            provider.device_inventory = list(self._detection.usb_cameras)
        return provider

    # ------------------------------------------------------------------
    # Private — auto-reconnect
    # ------------------------------------------------------------------

    def _start_reconnect(self) -> None:
        """Spawn the reconnect thread if not already running."""
        thread = self._reconnect_thread
        if thread is not None and thread.is_alive():
            return
        self._reconnect_stop.clear()
        self._reconnect_thread = threading.Thread(
            target=self._reconnect_loop,
            name="CameraSubsystem-reconnect",
            daemon=True,
        )
        self._reconnect_thread.start()

    def _reconnect_loop(self) -> None:
        """Wait → retry up to _MAX_RETRIES times; on exhaustion → ERROR."""
        while (
            not self._reconnect_stop.is_set()
            and self._retry_count < _MAX_RETRIES
        ):
            logger.info(
                "[CameraSubsystem] Reconnect attempt %d/%d in %.0fs",
                self._retry_count + 1,
                _MAX_RETRIES,
                _RETRY_WAIT_S,
            )
            self._reconnect_stop.wait(timeout=_RETRY_WAIT_S)
            if self._reconnect_stop.is_set():
                return

            self._retry_count += 1
            try:
                if self._backend is not None:
                    self._backend.reset()
                self._update_status_from_backend()
                if self._status == STATUS_CONNECTED:
                    logger.info(
                        "[CameraSubsystem] Reconnected on attempt %d",
                        self._retry_count,
                    )
                    self._retry_count = 0
                    self._error_code = None
                    self._last_error = None
                    return
            except Exception as exc:
                self._last_error = str(exc)
                logger.warning(
                    "[CameraSubsystem] Reconnect attempt %d failed: %s",
                    self._retry_count,
                    exc,
                )

        if not self._reconnect_stop.is_set():
            self._status = STATUS_ERROR
            if self._error_code is None:
                self._error_code = camera_errors.DEVICE_UNAVAILABLE
            self._last_error = (
                f"Failed to reconnect after {_MAX_RETRIES} attempts"
            )
            logger.error(
                "[CameraSubsystem] Giving up after %d reconnect attempts",
                _MAX_RETRIES,
            )

    # ------------------------------------------------------------------
    # Private — helpers
    # ------------------------------------------------------------------

    def _update_status_from_backend(self) -> None:
        if self._backend is None:
            self._status = STATUS_DISCONNECTED
            return
        backend_status = getattr(self._backend, "status", STATUS_DISCONNECTED)
        self._status = backend_status if isinstance(backend_status, str) else STATUS_ERROR
        if self._status == STATUS_ERROR:
            self._capture_backend_error(self._backend)
        elif self._status == STATUS_CONNECTED:
            # The current failure (if any) is gone; keep _last_error as history
            # so a fallback or previous fault stays diagnosable. Consumers show
            # it only while the camera is not connected.
            self._error_code = None

    def _capture_backend_error(self, backend) -> None:
        """Copy a backend's classified failure, ignoring mock attributes."""
        code = getattr(backend, "error_code", None)
        if isinstance(code, str) and code:
            self._error_code = code
        message = getattr(backend, "error_hint", None)
        if not isinstance(message, str) or not message:
            message = getattr(backend, "_error_message", None)
        if isinstance(message, str) and message:
            self._last_error = message

    def _record_failure(self, code: str, message: str) -> None:
        self._status = STATUS_ERROR
        self._error_code = code
        self._last_error = message
        logger.error("[CameraSubsystem] %s: %s", code, message)
