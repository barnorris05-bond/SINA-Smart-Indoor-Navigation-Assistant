"""
app/display.py

Display backends for the run loop. OpenCvDisplay is the minimal window
that reproduces the original main.py overlay (boxes, regions, FPS,
action/reason) plus a provenance line; Sprint B replaces it with the
full HUD in gui/. OpenCV is imported only when a window is requested.
"""

from abc import ABC, abstractmethod
from collections import Counter

from app.pipeline import FrameResult
from camera.device import Frame


class Display(ABC):
    @abstractmethod
    def show(self, frame: Frame, result: FrameResult, wait_ms: int = 1) -> bool:
        """Render one frame. Return False when the user asked to quit."""

    def close(self) -> None:
        return None


class NullDisplay(Display):
    def show(self, frame, result, wait_ms=1) -> bool:
        return True


class OpenCvDisplay(Display):
    WINDOW = "SINA"

    def __init__(self) -> None:
        try:
            import cv2
        except ImportError as error:
            raise RuntimeError(
                "OpenCV is required for the live window "
                "(pip install opencv-python) - or pass --headless."
            ) from error
        self._cv2 = cv2
        from utils.fps import FPS
        self._fps = FPS()

    def show(self, frame: Frame, result: FrameResult, wait_ms: int = 1) -> bool:
        cv2 = self._cv2
        from vision.drawing import (draw_boxes, draw_center_marker,
                                    draw_fps, draw_regions)
        img = frame.image.copy()
        img = draw_regions(img)
        img = draw_boxes(img, result.detections)
        img = draw_center_marker(img)
        img = draw_fps(img, self._fps.update())

        prov = Counter(d.distance_provenance for d in result.detections)
        badge = " ".join(f"{k}={v}" for k, v in sorted(prov.items())) or "no objects"
        cv2.putText(img, f"Action: {result.decision.action.name}", (10, 70),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(img, f"Reason: {result.decision.reason}", (10, 100),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(img, f"Distance: {badge}", (10, 125),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1, cv2.LINE_AA)
        cv2.imshow(self.WINDOW, img)
        key = cv2.waitKey(max(1, int(wait_ms))) & 0xFF
        return key not in (ord("q"), 27)

    def close(self) -> None:
        self._cv2.destroyAllWindows()
