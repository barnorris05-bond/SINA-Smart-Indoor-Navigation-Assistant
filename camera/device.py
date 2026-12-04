"""
camera/device.py

FrameSource abstraction: where RGB frames come from.

    OakFrameSource   live OAK-D / OAK-D Lite RGB (lazy DepthAI import)
    VideoFileSource  a video file         (--video PATH,     lazy cv2 import)
    ImageDirSource   a folder of images   (--image-dir PATH, lazy cv2 import)
    (simulation.source.SyntheticSource: deterministic generated scenes)

The rest of the pipeline only sees `Frame` objects, so switching between
recorded/synthetic input and live hardware is a CLI choice, not a code
change. Importing this module NEVER imports DepthAI or OpenCV; they are
imported inside open() of the source that needs them.

Frame.depth_mm and Frame.truth are populated ONLY by synthetic sources.
Real sources leave them empty (depth for live hardware comes from the
DepthProvider, not from the frame).
"""

import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Protocol, Tuple, runtime_checkable

import numpy as np

from utils.logger import logger

BBox = Tuple[int, int, int, int]  # (x1, y1, x2, y2)

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


class FrameSourceError(RuntimeError):
    """A frame source could not be opened or read (clear, user-facing)."""


@dataclass(frozen=True)
class TruthObject:
    """Ground-truth object of a synthetic frame (used by the TruthDetector stub)."""

    label: str
    bbox: BBox
    confidence: float = 0.9
    distance_m: Optional[float] = None


@dataclass
class Frame:
    """One input frame. `image` is BGR uint8, shape (H, W, 3)."""

    image: np.ndarray
    index: int
    timestamp: float                      # seconds (monotonic per source)
    depth_mm: Optional[np.ndarray] = None  # (H, W) uint16 mm; synthetic only
    truth: Tuple[TruthObject, ...] = ()    # synthetic only
    source: str = ""
    captured_at: Optional[float] = None     # monotonic clock, when known

    @property
    def shape(self) -> Tuple[int, int]:
        """(H, W)"""
        return self.image.shape[0], self.image.shape[1]


@runtime_checkable
class FrameConsumer(Protocol):
    """Optional hook: detectors/providers that need the whole Frame (not just pixels)."""

    def ingest(self, frame: Frame) -> None:
        ...


class FrameSource(ABC):
    """Interface every frame provider implements."""

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @property
    def is_live(self) -> bool:
        """True for real-time hardware (wall clock); False for replayable input."""
        return False

    @property
    def fps(self) -> Optional[float]:
        """Nominal frame rate if known (used for pacing windowed playback)."""
        return None

    @abstractmethod
    def open(self) -> None:
        ...

    @abstractmethod
    def close(self) -> None:
        ...

    @abstractmethod
    def read(self) -> Optional[Frame]:
        """Next frame, or None at end of stream."""
        ...

    def __enter__(self) -> "FrameSource":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()


# ==========================================================
# Live OAK-D (RGB only; depth comes from the DepthProvider)
# ==========================================================

class OakFrameSource(FrameSource):
    """Live RGB from the OAK-D via CameraManager. Imports DepthAI lazily."""

    def __init__(self, enable_stereo: bool = False) -> None:
        self._enable_stereo = enable_stereo
        self.camera_manager = None
        self._index = 0

    @property
    def name(self) -> str:
        return "oak_live"

    @property
    def is_live(self) -> bool:
        return True

    def open(self) -> None:
        try:
            from camera.camera_manager import CameraManager  # imports depthai
        except ImportError as error:
            raise FrameSourceError(
                f"DepthAI is not installed ({error}). Install requirements for "
                "the OAK-D, or run without hardware (default synthetic input)."
            ) from error
        manager = CameraManager(enable_stereo=self._enable_stereo)
        try:
            manager.start()
        except Exception as error:
            raise FrameSourceError(f"OAK-D camera failed to start: {error}") from error
        self.camera_manager = manager

    def close(self) -> None:
        if self.camera_manager is not None:
            self.camera_manager.stop()
            self.camera_manager = None

    def read(self) -> Optional[Frame]:
        if self.camera_manager is None:
            return None
        image = self.camera_manager.get_rgb_frame()
        if image is None:
            return None
        frame = Frame(image=image, index=self._index,
                      timestamp=time.time(), source=self.name)
        self._index += 1
        return frame


# ==========================================================
# Recorded input (OpenCV, lazy)
# ==========================================================

def _require_cv2():
    try:
        import cv2
    except ImportError as error:
        raise FrameSourceError(
            "OpenCV is required to read video/image files "
            "(pip install opencv-python)."
        ) from error
    return cv2


def _natural_key(path: Path):
    return [int(t) if t.isdigit() else t.lower()
            for t in re.split(r"(\d+)", path.name)]


class VideoFileSource(FrameSource):
    """Frames from a video file. Timestamps are frame_index / fps (deterministic)."""

    DEFAULT_FPS = 30.0

    def __init__(self, path, loop: bool = False) -> None:
        self._path = Path(path)
        self._loop = loop
        self._cap = None
        self._cv2 = None
        self._fps = self.DEFAULT_FPS
        self._index = 0

    @property
    def name(self) -> str:
        return f"video:{self._path.name}"

    @property
    def fps(self) -> Optional[float]:
        return self._fps

    def open(self) -> None:
        if not self._path.is_file():
            raise FrameSourceError(f"video file not found: {self._path}")
        cv2 = _require_cv2()
        cap = cv2.VideoCapture(str(self._path))
        if not cap.isOpened():
            raise FrameSourceError(f"could not open video: {self._path}")
        reported = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        self._fps = reported if reported > 0 else self.DEFAULT_FPS
        self._cv2, self._cap, self._index = cv2, cap, 0

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def read(self) -> Optional[Frame]:
        if self._cap is None:
            return None
        ok, image = self._cap.read()
        if not ok and self._loop and self._index > 0:
            self._cap.set(self._cv2.CAP_PROP_POS_FRAMES, 0)
            ok, image = self._cap.read()
        if not ok or image is None:
            return None
        frame = Frame(image=image, index=self._index,
                      timestamp=self._index / self._fps, source=self.name)
        self._index += 1
        return frame


class ImageDirSource(FrameSource):
    """Frames from a directory of images, in natural filename order."""

    def __init__(self, path, loop: bool = False, fps: float = 15.0) -> None:
        self._path = Path(path)
        self._loop = loop
        self._fps = float(fps)
        self._files: List[Path] = []
        self._cv2 = None
        self._pos = 0
        self._index = 0

    @property
    def name(self) -> str:
        return f"images:{self._path.name}"

    @property
    def fps(self) -> Optional[float]:
        return self._fps

    def open(self) -> None:
        if not self._path.is_dir():
            raise FrameSourceError(f"image directory not found: {self._path}")
        self._files = sorted(
            (p for p in self._path.iterdir()
             if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS),
            key=_natural_key,
        )
        if not self._files:
            raise FrameSourceError(f"no images ({', '.join(IMAGE_EXTENSIONS)}) in: {self._path}")
        self._cv2 = _require_cv2()
        self._pos = self._index = 0

    def close(self) -> None:
        self._files = []

    def read(self) -> Optional[Frame]:
        while self._files:
            if self._pos >= len(self._files):
                if not self._loop:
                    return None
                self._pos = 0
            path = self._files[self._pos]
            self._pos += 1
            image = self._cv2.imread(str(path))
            if image is None:
                logger.warning(f"ImageDirSource: unreadable image skipped: {path.name}")
                if self._pos >= len(self._files) and not self._loop:
                    return None
                continue
            frame = Frame(image=image, index=self._index,
                          timestamp=self._index / self._fps, source=self.name)
            self._index += 1
            return frame
        return None


# ==========================================================
# Live camera through CameraSubsystem (OAK-D or USB webcam)
# ==========================================================

class CameraSubsystemSource(FrameSource):
    """
    Live RGB from CameraSubsystem, which picks OAK-D or a USB webcam.

    This is the source the application uses for `--camera` and for a numeric
    `--webcam INDEX`, so the selected backend, its status, its depth provider
    and the IPC bridge all describe the same camera object.

    A frame is returned only when the camera produced a LIVE frame in this
    read. While disconnected or stalled the source yields None, which the
    runner treats as "no frame yet" for a live source (sleep, retry) instead
    of feeding a frozen image to perception.
    """

    def __init__(self, mode=None, device_index: int = 0, subsystem=None,
                 strict: bool = False) -> None:
        from config.camera import CameraMode  # noqa: PLC0415
        self._mode = mode if mode is not None else CameraMode.AUTO
        self._device_index = int(device_index)
        self._strict = bool(strict)
        self._camera = subsystem
        self._index = 0
        self._dropped_frames = 0
        self._last_seq = 0

    # -- identity -------------------------------------------------------

    @property
    def name(self) -> str:
        backend = self._camera.active_backend if self._camera is not None else "none"
        if backend == "oak":
            return "oak_live"
        if backend == "usb":
            return f"webcam:{self._device_index}"
        return "camera:none"

    @property
    def is_live(self) -> bool:
        return True

    @property
    def fps(self) -> Optional[float]:
        if self._camera is None:
            return None
        return self._camera.fps_capture

    @property
    def dropped_frames(self) -> int:
        return self._dropped_frames

    @property
    def camera_subsystem(self):
        """The shared CameraSubsystem (used by the depth factory and bridge)."""
        return self._camera

    @property
    def camera_manager(self):
        """No CameraManager here; the subsystem owns the backend."""
        return None

    # -- lifecycle ------------------------------------------------------

    def open(self) -> None:
        if self._camera is None:
            from camera.subsystem import CameraSubsystem  # noqa: PLC0415
            self._camera = CameraSubsystem(
                mode=self._mode,
                device_index=self._device_index,
                strict=self._strict,
            )
        try:
            self._camera.start()
        except Exception as error:
            raise FrameSourceError(f"camera failed to start: {error}") from error
        self._index = 0

    def close(self) -> None:
        if self._camera is not None:
            self._camera.stop()

    def read(self) -> Optional[Frame]:
        if self._camera is None:
            return None
        image = self._camera.get_rgb_frame()
        if image is None:
            return None
        captured_at = time.monotonic()
        frame = Frame(
            image=image,
            index=self._index,
            timestamp=time.time(),
            source=self.name,
            captured_at=captured_at,
        )
        self._index += 1
        return frame


def __getattr__(name: str):
    if name == "WebcamFrameSource":
        from camera.webcam import WebcamFrameSource
        return WebcamFrameSource
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
