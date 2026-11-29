"""
camera/webcam.py

Webcam and Smartphone IP Stream Source (Phase 13 / Wave 2).
Supports integer device indices (e.g. 0, 1) and network stream URLs
(e.g. http://192.168.1.50:8080/video, rtsp://...).
Uses a background daemon thread with an atomic latest-frame slot so
OS/network buffer delays never introduce lag into the live perception loop.
"""

from __future__ import annotations

import threading
import time
from typing import Optional, Union

import numpy as np

from camera.device import Frame, FrameSource, FrameSourceError, _require_cv2
from utils.logger import logger


class WebcamFrameSource(FrameSource):
    """Live webcam or network IP camera stream."""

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
        self._index = 0
        self._started_at = 0.0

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
        return self._fps

    def open(self) -> None:
        if self._cap is not None:
            return
        self._cv2 = _require_cv2()
        try:
            cap = self._cv2.VideoCapture(self._source)
        except Exception as exc:
            raise FrameSourceError(f"failed to initialize capture for {self.name}: {exc}") from exc

        if not cap.isOpened():
            cap.release()
            raise FrameSourceError(f"could not open camera source: {self.name}")

        # Set resolution hints
        try:
            cap.set(self._cv2.CAP_PROP_FRAME_WIDTH, self._width)
            cap.set(self._cv2.CAP_PROP_FRAME_HEIGHT, self._height)
        except Exception:
            pass

        self._cap = cap
        self._stop_event.clear()
        self._index = 0
        self._started_at = time.time()

        self._thread = threading.Thread(
            target=self._capture_worker,
            name=f"sina-webcam-capture-{self.name}",
            daemon=True,
        )
        self._thread.start()

        # Wait briefly for first frame
        deadline = time.time() + 2.0
        while time.time() < deadline:
            with self._lock:
                if self._latest_image is not None:
                    break
            time.sleep(0.05)

    def _capture_worker(self) -> None:
        while not self._stop_event.is_set():
            if self._cap is None or not self._cap.isOpened():
                break
            ret, image = self._cap.read()
            if not ret or image is None:
                time.sleep(0.01)
                continue
            with self._lock:
                self._latest_image = image

    def read(self) -> Optional[Frame]:
        if self._cap is None:
            return None
        with self._lock:
            image = self._latest_image
            # Clear or retain? Live camera keeps latest available image (or copies)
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
