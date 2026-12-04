"""
camera/usb_provider.py

USBCameraProvider — OpenCV-backed webcam capture with a threaded read loop.

Design notes:
- A background thread owns the VideoCapture handle and pushes frames into a
  queue.Queue(maxsize=2); the main loop calls get_rgb_frame() which is
  non-blocking.
- Depth is never available from a USB webcam: get_depth_frame() always
  returns None and depth_status is always "DEPTH_DISABLED".
- After 10 consecutive frame failures the provider transitions to
  DISCONNECTED and stops the read loop.
- Windows backends are tried in order (Media Foundation, DirectShow, AUTO)
  instead of assuming one works: MSMF is the modern default but some USB
  drivers and virtual cameras only work through DirectShow.
- Opening is verified with a real first frame. "isOpened() returned True" is
  not proof of capture; a device can open and never deliver a frame (wrong
  mode, busy driver). If no frame arrives the mode is retried once with the
  driver defaults.
- Failures are classified (camera/errors.py) using evidence: the Windows
  privacy consent store, the device inventory from camera/detector.py, and
  which capture backends were attempted.
- stop() and reset() never raise.
"""

import logging
import platform
import queue
import threading
import time
from typing import List, Optional

import numpy as np

from camera import errors as camera_errors
from camera import windows_permissions

logger = logging.getLogger(__name__)

# Camera status constants (match CameraManager convention).
STATUS_DISCONNECTED = "DISCONNECTED"
STATUS_CONNECTING = "CONNECTING"
STATUS_CONNECTED = "CONNECTED"
STATUS_ERROR = "ERROR"

DEPTH_DISABLED = "DEPTH_DISABLED"

# Consecutive frame-read failures before declaring DISCONNECTED.
_MAX_CONSECUTIVE_ERRORS = 10

# Default capture dimensions / frame rate requested from VideoCapture.
_DEFAULT_WIDTH = 640
_DEFAULT_HEIGHT = 400
_DEFAULT_FPS = 30

# Sleep between reads when a frame arrives (target ~30 fps read loop).
_FRAME_SLEEP_S = 1.0 / _DEFAULT_FPS

# How long to wait for the first real frame after the handle opens.
_FIRST_FRAME_TIMEOUT_S = 1.5

# Capture backend preference per platform (names resolved against cv2 so an
# OpenCV build without a given backend simply skips it).
_BACKEND_PREFERENCE = {
    "Windows": ("CAP_MSMF", "CAP_DSHOW", "CAP_ANY"),
    "Darwin": ("CAP_AVFOUNDATION", "CAP_ANY"),
    "Linux": ("CAP_V4L2", "CAP_ANY"),
}


class USBCameraProvider:
    """
    OpenCV-based USB webcam provider.

    Parameters
    ----------
    device_index : int
        Index passed to cv2.VideoCapture.  Must be 0-9.
    """

    def __init__(self, device_index: int = 0) -> None:
        if not (0 <= device_index <= 9):
            raise ValueError(
                f"device_index must be 0-9, got {device_index!r}"
            )
        self._device_index = device_index
        self.status: str = STATUS_DISCONNECTED
        self._depth_status: str = DEPTH_DISABLED

        self._cap = None           # cv2.VideoCapture instance
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._frame_queue: queue.Queue = queue.Queue(maxsize=2)
        self._last_frame: Optional[np.ndarray] = None
        self._last_frame_at: float = 0.0
        self._consecutive_errors: int = 0
        self._error_message: Optional[str] = None
        self._error_code: Optional[str] = None
        self._error_hint: Optional[str] = None

        # Evidence for failure classification: indices that enumeration could
        # open. None means "not inventoried" (classification stays honest).
        self.device_inventory: Optional[List[int]] = None

        # Diagnostics for the HUD / logs.
        self.backend_name: Optional[str] = None
        self.resolution: Optional[tuple] = None
        self.negotiated_fps: Optional[float] = None
        # One entry per backend attempted during the last start():
        # {"backend", "opened", "frames", "error"}.
        self.backend_attempts: List[dict] = []

    # ------------------------------------------------------------------
    # Protocol property
    # ------------------------------------------------------------------

    @property
    def depth_status(self) -> str:
        return self._depth_status

    @property
    def error_code(self) -> Optional[str]:
        return self._error_code

    @property
    def error_hint(self) -> Optional[str]:
        return self._error_hint

    @property
    def last_frame_age_s(self) -> Optional[float]:
        if self._last_frame_at <= 0.0:
            return None
        return max(0.0, time.monotonic() - self._last_frame_at)

    @property
    def measured_fps(self) -> Optional[float]:
        return None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Open the capture handle and start the background read thread."""
        if self.status == STATUS_CONNECTED:
            logger.info("[USBCameraProvider] Already running on index %d", self._device_index)
            return
        if self._thread is not None and self._thread.is_alive():
            # Never run two capture threads against one device.
            logger.warning(
                "[USBCameraProvider] Capture thread still shutting down; not starting another"
            )
            return

        self.status = STATUS_CONNECTING
        self._stop_event.clear()
        self._clear_error()

        try:
            import cv2  # noqa: PLC0415
        except ImportError as exc:
            self._fail(camera_errors.CV2_MISSING, detail=str(exc))
            return

        # Each backend must prove a frame before it is accepted: a handle that
        # opens but never streams is a failed attempt, not a working camera.
        # This is what makes the fallback useful in practice (a camera held by
        # another MSMF app still streams through DirectShow).
        cap, attempts = self._open_verified(cv2)
        if cap is None:
            logger.warning(
                "[USBCameraProvider] index=%d: no backend delivered a frame in "
                "requested mode (attempts=%s); retrying with driver defaults",
                self._device_index,
                self._summarize_attempts(attempts),
            )
            # Second chance: the preferred backend only, driver defaults. If
            # it still produces nothing the device cannot stream, and we stop
            # opening it rather than cycling handles.
            default_cap, default_attempts = self._open_verified(
                cv2, request_mode=False, only_preferred=True
            )
            attempts = attempts + default_attempts
            self.backend_attempts = attempts
            if default_cap is None:
                self._fail(
                    self._classify_open_failure(attempts), attempts=attempts
                )
                return
            cap = default_cap

        self._apply_settings(cap, cv2, already_open=True)

        self._cap = cap
        self._consecutive_errors = 0
        self._error_message = None
        self.status = STATUS_CONNECTED
        self._last_frame_at = time.monotonic()

        actual_w = int(self._safe_get(cap, cv2, "CAP_PROP_FRAME_WIDTH", 0))
        actual_h = int(self._safe_get(cap, cv2, "CAP_PROP_FRAME_HEIGHT", 0))
        actual_fps = float(self._safe_get(cap, cv2, "CAP_PROP_FPS", 0.0) or 0.0)
        self.resolution = (actual_w, actual_h)
        self.negotiated_fps = actual_fps or None
        logger.info(
            "[USBCameraProvider] Opened index=%d backend=%s actual=%dx%d @%.1f fps",
            self._device_index, self.backend_name, actual_w, actual_h, actual_fps,
        )

        self._thread = threading.Thread(
            target=self._read_loop,
            name=f"USBCapture-{self._device_index}",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the read loop and release the capture handle."""
        self._stop_event.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=2.0)
            self._thread = None
        self._release_cap()
        self.status = STATUS_DISCONNECTED
        logger.info("[USBCameraProvider] Stopped (index=%d)", self._device_index)

    def reset(self) -> None:
        """Stop then re-open (reconnect)."""
        logger.info("[USBCameraProvider] Resetting (index=%d)", self._device_index)
        self.stop()
        time.sleep(0.1)
        self.start()

    # ------------------------------------------------------------------
    # Frame access
    # ------------------------------------------------------------------

    def get_rgb_frame(self) -> Optional[np.ndarray]:
        """
        Return the latest BGR888 frame, or None if the queue is empty.

        Drains to the newest frame; callers never get stale data.
        """
        frame = None
        try:
            while True:
                frame = self._frame_queue.get_nowait()
        except queue.Empty:
            pass

        if frame is not None:
            self._last_frame = frame
            self._last_frame_at = time.monotonic()
            return frame
        return None

    def get_depth_frame(self) -> None:
        """Always returns None — depth not available from USB webcam."""
        return None

    # ------------------------------------------------------------------
    # Depth status
    # ------------------------------------------------------------------

    def is_depth_available(self) -> bool:
        return False

    def get_depth_health(self) -> dict:
        return {
            "depth_status": DEPTH_DISABLED,
            "frame_count": 0,
            "measured_fps": None,
            "seconds_since_last_frame": None,
        }

    # ------------------------------------------------------------------
    # Connection status
    # ------------------------------------------------------------------

    def is_connected(self) -> bool:
        return self.status == STATUS_CONNECTED

    def get_status(self) -> str:
        """
        Return the current status string.  Includes error_message when
        status is ERROR so callers can surface diagnostics.
        """
        return self.status

    def get_status_detail(self) -> dict:
        """Extended status dict for diagnostics."""
        return {
            "status": self.status,
            "depth_status": self._depth_status,
            "device_index": self._device_index,
            "error_message": self._error_message,
            "error_code": self._error_code,
            "error_hint": self._error_hint,
            "consecutive_errors": self._consecutive_errors,
            "backend_name": self.backend_name,
            "resolution": list(self.resolution) if self.resolution else None,
            "negotiated_fps": self.negotiated_fps,
            "backend_attempts": list(self.backend_attempts),
            "last_frame_age_s": self.last_frame_age_s,
            "last_frame_at": self._last_frame_at or None,
        }

    # ------------------------------------------------------------------
    # Private — capture setup
    # ------------------------------------------------------------------

    def _backend_candidates(self, cv2) -> tuple:
        names = _BACKEND_PREFERENCE.get(platform.system(), ("CAP_ANY",))
        resolved = []
        for name in names:
            value = getattr(cv2, name, None)
            if value is not None:
                resolved.append((name, value))
        if not resolved:
            resolved.append(("CAP_ANY", 0))
        return tuple(resolved)

    def _open_verified(self, cv2, request_mode: bool = True, only_preferred: bool = False):
        """
        Try the platform capture backends in order, accepting only one that
        actually delivers a frame.

        A handle that opens but never streams is released before the next
        backend is tried, so a failed attempt never keeps the device and never
        produces a half-working camera.

        Returns (cap_or_None, attempts) where each attempt is
        {"backend", "opened", "frames", "error"}.
        """
        candidates = self._backend_candidates(cv2)
        if only_preferred:
            candidates = candidates[:1]
        attempts: List[dict] = []
        for name, flag in candidates:
            cap = None
            try:
                cap = cv2.VideoCapture(self._device_index, flag)
            except Exception as exc:  # pragma: no cover - driver dependent
                logger.debug(
                    "[USBCameraProvider] backend %s raised for index %d: %s",
                    name, self._device_index, exc,
                )
                attempts.append(
                    {"backend": name, "opened": False, "frames": 0, "error": str(exc)}
                )
                continue

            if cap is None or not cap.isOpened():
                self._release_cap(cap)
                attempts.append(
                    {"backend": name, "opened": False, "frames": 0, "error": "open failed"}
                )
                continue

            if request_mode:
                self._request_mode(cap, cv2)
            if self._wait_first_frame(cap):
                attempts.append(
                    {"backend": name, "opened": True, "frames": 1, "error": None}
                )
                self.backend_name = name
                self.backend_attempts = attempts
                logger.info(
                    "[USBCameraProvider] index=%d streaming on %s",
                    self._device_index, name,
                )
                return cap, attempts

            # Opened but silent: release before the next backend claims the
            # device, otherwise the failed handle can block the working one.
            self._release_cap(cap)
            attempts.append(
                {
                    "backend": name,
                    "opened": True,
                    "frames": 0,
                    "error": "opened but produced no frame",
                }
            )
            logger.warning(
                "[USBCameraProvider] index=%d: %s opened but produced no frame; "
                "trying the next backend",
                self._device_index, name,
            )
        return None, attempts

    @staticmethod
    def _summarize_attempts(attempts: List[dict]) -> str:
        return ", ".join(
            f"{a['backend']}={'frames' if a['frames'] else ('no-frame' if a['opened'] else 'no-open')}"
            for a in attempts
        )

    @staticmethod
    def _safe_get(cap, cv2, prop_name: str, default):
        try:
            value = cap.get(getattr(cv2, prop_name))
            if isinstance(value, (int, float)):
                return value
        except Exception:  # pragma: no cover - mocked / unusual backend
            pass
        return default

    def _request_mode(self, cap, cv2) -> None:
        """Ask the driver for the target mode; the driver may ignore it."""
        for prop, value in (
            ("CAP_PROP_FRAME_WIDTH", _DEFAULT_WIDTH),
            ("CAP_PROP_FRAME_HEIGHT", _DEFAULT_HEIGHT),
            ("CAP_PROP_FPS", _DEFAULT_FPS),
        ):
            try:
                cap.set(getattr(cv2, prop), value)
            except Exception:  # pragma: no cover - driver dependent
                pass

    def _apply_settings(self, cap, cv2, already_open: bool = False) -> None:
        if not already_open:
            return
        # A reopened handle in default mode still reports what it settled on.
        logger.debug(
            "[USBCameraProvider] index=%d reopened in default mode", self._device_index
        )

    def _wait_first_frame(self, cap) -> bool:
        """Read until a real frame arrives or the timeout expires."""
        deadline = time.monotonic() + _FIRST_FRAME_TIMEOUT_S
        while time.monotonic() < deadline:
            try:
                ret, frame = cap.read()
            except Exception:  # pragma: no cover - driver dependent
                ret, frame = False, None
            if ret and frame is not None and getattr(frame, "size", 0):
                # Only prove capture works here; the read loop is the single
                # producer, so the queue is never seeded twice.
                self._last_frame = frame
                self._last_frame_at = time.monotonic()
                return True
            time.sleep(0.03)
        return False

    # ------------------------------------------------------------------
    # Private — read loop
    # ------------------------------------------------------------------

    def _read_loop(self) -> None:
        """Background thread: read frames from VideoCapture into the queue."""
        import cv2  # noqa: PLC0415,F401 - imported for parity/backends

        while not self._stop_event.is_set():
            cap = self._cap
            if cap is None or not cap.isOpened():
                self.status = STATUS_DISCONNECTED
                break

            try:
                ret, frame = cap.read()
            except Exception as exc:  # pragma: no cover - driver dependent
                logger.debug("[USBCameraProvider] read raised: %s", exc)
                ret, frame = False, None

            if ret and frame is not None:
                self._consecutive_errors = 0
                # Drop oldest frame on overflow to stay fresh.
                if self._frame_queue.full():
                    try:
                        self._frame_queue.get_nowait()
                    except queue.Empty:
                        pass
                try:
                    self._frame_queue.put_nowait(frame)
                except queue.Full:
                    pass
            else:
                self._consecutive_errors += 1
                if self._consecutive_errors >= _MAX_CONSECUTIVE_ERRORS:
                    logger.warning(
                        "[USBCameraProvider] %d consecutive frame failures — "
                        "transitioning to DISCONNECTED (index=%d)",
                        _MAX_CONSECUTIVE_ERRORS,
                        self._device_index,
                    )
                    # A stream that stops mid-session is a disconnect (unplug,
                    # driver reset) — classify it as such; start() owns the
                    # "never streamed at all" diagnosis.
                    self._error_code = camera_errors.DEVICE_BUSY
                    self._error_message = camera_errors.explain(
                        camera_errors.DEVICE_BUSY,
                        index=self._device_index,
                        os_name=platform.system(),
                    )
                    self.status = STATUS_DISCONNECTED
                    break

            time.sleep(_FRAME_SLEEP_S)

    # ------------------------------------------------------------------
    # Private — helpers
    # ------------------------------------------------------------------

    def _release_cap(self, cap=None) -> None:
        target = cap if cap is not None else self._cap
        if target is not None:
            try:
                target.release()
            except Exception as exc:  # pragma: no cover
                logger.debug("[USBCameraProvider] cap.release() raised: %s", exc)
        if cap is None or cap is self._cap:
            self._cap = None

    def _clear_error(self) -> None:
        self._error_message = None
        self._error_code = None
        self._error_hint = None

    def _fail(
        self,
        code: str,
        *,
        attempts: Optional[List[dict]] = None,
        detail: Optional[str] = None,
    ) -> None:
        os_name = platform.system()
        message = camera_errors.explain(
            code, index=self._device_index, os_name=os_name, detail=detail
        )
        if attempts:
            message += f" (capture backends: {self._summarize_attempts(attempts)})"
        self.status = STATUS_ERROR
        self._error_code = code
        self._error_message = message
        self._error_hint = camera_errors.explain(
            code, index=self._device_index, os_name=os_name
        )
        logger.error("[USBCameraProvider] %s: %s", code, message)

    def _privacy_blocked(self) -> bool:
        """Consult the Windows consent store, only on Windows."""
        if platform.system() != "Windows":
            return False
        try:
            return bool(windows_permissions.privacy_state()["blocked"])
        except Exception:  # pragma: no cover - defensive
            return False

    def _classify_open_failure(self, attempts: List[dict]) -> str:
        """
        Pick a failure code from evidence, not from a guess.

        Order matters: a declared Windows "Deny" is the only explanation that
        names the cause, so it wins when we also have a capture failure. Then
        the device inventory separates "no such device" from "exists but will
        not stream", and whether any backend managed to open separates a
        driver/stream failure from a device refused by every backend.
        """
        any_opened = any(bool(a.get("opened")) for a in attempts)

        if self._privacy_blocked():
            return camera_errors.PERMISSION_DENIED
        inventory = self.device_inventory
        if inventory is not None:
            if self._device_index not in inventory:
                return camera_errors.DEVICE_NOT_FOUND
            # Enumerated, but no backend produced a frame.
            return camera_errors.DRIVER_ERROR if any_opened else camera_errors.DEVICE_BUSY
        if any_opened:
            return camera_errors.DRIVER_ERROR
        # Every backend refused the handle: cannot separate busy from a
        # permission state we could not read.
        return camera_errors.DEVICE_UNAVAILABLE
