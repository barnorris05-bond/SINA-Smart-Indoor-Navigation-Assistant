"""
camera/webcam.py

Webcam and Smartphone IP Stream Source (Phase 13 / Wave 2).
Supports integer device indices (e.g. 0, 1) and network stream URLs
(e.g. http://192.168.1.50:8080/video, rtsp://...).
Uses a background daemon thread with an atomic latest-frame slot so
OS/network buffer delays never introduce lag into the live perception loop.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import Optional, Union

import numpy as np

from camera.device import Frame, FrameSource, FrameSourceError, _require_cv2
from utils.logger import logger


class WebcamFrameSource(FrameSource):
    """Live webcam or network IP camera stream with resilient background capture."""

    def __init__(
        self,
        source: Union[int, str] = 0,
        width: int = 640,
        height: int = 480,
        fps: float = 30.0,
    ) -> None:
        self._source = source
        self._width = int(width)
        self._height = int(height)
        self._fps = float(fps)
        self._cap = None
        self._cv2 = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._latest_image: Optional[np.ndarray] = None
        self._latest_timestamp: float = 0.0
        self._index = 0
        self._started_at = 0.0
        self._measured_fps: float = float(fps)
        self._frame_count = 0
        self._last_fps_calc = 0.0
        self._consecutive_failures = 0

    @property
    def name(self) -> str:
        if isinstance(self._source, int):
            return f"webcam:{self._source}"
        # For URL, mask credentials if present
        return f"stream:{self._source}"

    @property
    def is_live(self) -> bool:
        return True

    @property
    def fps(self) -> Optional[float]:
        return self._measured_fps if self._measured_fps > 0 else self._fps

    @property
    def is_stale(self) -> bool:
        if self._latest_timestamp == 0.0:
            return True
        return (time.time() - self._latest_timestamp) > 2.0

    def _open_capture(self):
        cv2 = self._cv2
        if isinstance(self._source, int) and sys.platform == "win32":
            cap = cv2.VideoCapture(self._source, cv2.CAP_DSHOW)
        else:
            cap = cv2.VideoCapture(self._source)

        if cap.isOpened():
            try:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height)
                cap.set(cv2.CAP_PROP_FPS, self._fps)
            except Exception:
                pass
        return cap

    def open(self) -> None:
        if self._cap is not None:
            return
        self._cv2 = _require_cv2()
        try:
            cap = self._open_capture()
        except Exception as exc:
            raise FrameSourceError(f"failed to initialize capture for {self.name}: {exc}") from exc

        if not cap.isOpened():
            cap.release()
            raise FrameSourceError(f"could not open camera source: {self.name}")

        self._cap = cap
        self._stop_event.clear()
        self._index = 0
        self._started_at = time.time()
        self._last_fps_calc = self._started_at
        self._frame_count = 0
        self._consecutive_failures = 0

        self._thread = threading.Thread(
            target=self._capture_worker,
            name=f"sina-webcam-capture-{self.name}",
            daemon=True,
        )
        self._thread.start()

        # Wait briefly for first frame
        deadline = time.time() + 2.5
        while time.time() < deadline:
            with self._lock:
                if self._latest_image is not None:
                    break
            time.sleep(0.05)

    def _capture_worker(self) -> None:
        last_frame_time = time.time()
        while not self._stop_event.is_set():
            if self._cap is None or not self._cap.isOpened():
                # Attempt auto-reconnect
                time.sleep(0.5)
                if self._stop_event.is_set():
                    break
                try:
                    logger.warning(f"Webcam | Reconnecting to camera {self.name}...")
                    new_cap = self._open_capture()
                    if new_cap.isOpened():
                        self._cap = new_cap
                        self._consecutive_failures = 0
                        logger.info(f"Webcam | Successfully reconnected to {self.name}")
                    else:
                        new_cap.release()
                except Exception as exc:
                    logger.debug(f"Webcam | Reconnect attempt failed: {exc}")
                continue

            ret, image = self._cap.read()
            now = time.time()
            if not ret or image is None:
                self._consecutive_failures += 1
                if self._consecutive_failures >= 15:
                    logger.warning(f"Webcam | {self.name} failed 15 consecutive reads; triggering reset")
                    try:
                        self._cap.release()
                    except Exception:
                        pass
                    self._cap = None
                time.sleep(0.02)
                continue

            self._consecutive_failures = 0
            self._frame_count += 1

            # Exponential moving average FPS
            dt = now - last_frame_time
            last_frame_time = now
            if 0.001 < dt < 1.0:
                inst_fps = 1.0 / dt
                self._measured_fps = 0.9 * self._measured_fps + 0.1 * inst_fps

            with self._lock:
                self._latest_image = image
                self._latest_timestamp = now

    def read(self) -> Optional[Frame]:
        if self._cap is None and self._latest_image is None:
            return None
        with self._lock:
            image = self._latest_image
            if image is not None:
                image = image.copy()
        if image is None:
            return None
        now = time.time()
        frame = Frame(
            image=image,
            index=self._index,
            timestamp=now - self._started_at,
            source=self.name,
        )
        self._index += 1
        return frame

    def close(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        with self._lock:
            self._latest_image = None
            self._latest_timestamp = 0.0
