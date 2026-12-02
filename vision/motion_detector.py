"""
vision/motion_detector.py

OpenCV Background Subtraction & Motion Obstacle Detector (Phase 9 fallback).
Detects moving foreground obstacles using cv2.createBackgroundSubtractorMOG2.
Provides zero-model-download vision detection for live camera feeds when deep weights are unavailable.
"""

from __future__ import annotations

from typing import List, Optional

import numpy as np

from utils.logger import logger
from vision.object_detector import BoundingBox, DetectedObject, ObjectDetector


class MotionObstacleDetector(ObjectDetector):
    """Detects moving obstacles in a camera stream using background subtraction and contour analysis."""

    provenance = "HEURISTIC"
    source_id = "motion"

    def __init__(
        self,
        history: int = 200,
        var_threshold: float = 25.0,
        min_area: int = 1200,
    ) -> None:
        self.history = history
        self.var_threshold = var_threshold
        self.min_area = min_area
        self._subtractor = None
        self._kernel = None
        self.loaded = False

    def load_model(self) -> None:
        import cv2

        self._subtractor = cv2.createBackgroundSubtractorMOG2(
            history=self.history,
            varThreshold=self.var_threshold,
            detectShadows=False,
        )
        self._kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        self.loaded = True
        logger.info("MotionObstacleDetector | MOG2 background subtractor initialized.")

    def detect(self, frame: np.ndarray) -> List[DetectedObject]:
        if not self.loaded:
            self.load_model()

        if frame is None or frame.size == 0:
            return []

        import cv2

        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame

        mask = self._subtractor.apply(gray)
        # Morphological opening to filter salt noise, followed by dilation
        cv2.morphologyEx(mask, cv2.MORPH_OPEN, self._kernel, dst=mask)
        cv2.dilate(mask, self._kernel, iterations=2, dst=mask)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        detections: List[DetectedObject] = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < self.min_area:
                continue

            bx, by, bw, bh = cv2.boundingRect(cnt)
            # Filter unrealistic aspect ratios or edge artifacts
            if bh < 25 or bw < 25:
                continue

            x1 = max(0, min(w - 1, bx))
            y1 = max(0, min(h - 1, by))
            x2 = max(x1 + 1, min(w, bx + bw))
            y2 = max(y1 + 1, min(h, by + bh))

            # Confidence estimated based on contour solidity / area
            conf = min(0.95, max(0.50, 0.50 + 0.45 * (area / (w * h * 0.25))))

            detections.append(
                DetectedObject(
                    label="obstacle",
                    confidence=float(conf),
                    bbox=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2),
                )
            )

        return detections
