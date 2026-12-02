"""
vision/detection_manager.py
Enriches raw detections with tracking IDs and external priority policies.
"""

import math
from dataclasses import replace
from typing import List, Optional
from .object_detector import BoundingBox, DetectedObject
from config.navigation import OBJECT_PRIORITIES, MIN_CONFIDENCE
from utils.logger import logger


class DetectionManager:
    """Processes raw detections and adds navigation-friendly metadata."""

    def process(
        self,
        detections: List[DetectedObject],
        frame_width: int,
        frame_height: Optional[int] = None,
        *,
        frame_index: Optional[int] = None,
        frame_timestamp: Optional[float] = None,
        detection_provenance: str = "UNAVAILABLE",
        detection_source: Optional[str] = None,
    ) -> List[DetectedObject]:
        """Enrich detections with dynamic spatial regions and shared configuration priorities."""
        enriched = []
        seen = set()
        if frame_width <= 0 or (frame_height is not None and frame_height <= 0):
            raise ValueError("frame dimensions must be positive")

        left_boundary = frame_width // 3
        right_boundary = 2 * frame_width // 3

        for det in detections:
            if not isinstance(det, DetectedObject):
                logger.warning("DetectionManager | ignoring non-DetectedObject inference output")
                continue
            try:
                confidence = float(det.confidence)
                coords = tuple(float(v) for v in (
                    det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2
                ))
                class_id = det.class_id
                if class_id is not None:
                    if isinstance(class_id, bool) or int(class_id) != class_id:
                        raise ValueError("class ID must be an integer")
                    class_id = int(class_id)
            except (AttributeError, TypeError, ValueError, OverflowError):
                logger.warning("DetectionManager | ignoring malformed detection output")
                continue
            if (
                not isinstance(det.label, str)
                or not det.label.strip()
                or not math.isfinite(confidence)
                or not 0.0 <= confidence <= 1.0
                or (class_id is not None and class_id < 0)
                or not all(math.isfinite(v) for v in coords)
            ):
                logger.warning("DetectionManager | ignoring detection with invalid label, confidence, or box")
                continue
            if confidence < MIN_CONFIDENCE:
                continue

            x1, y1, x2, y2 = (int(v) for v in coords)
            x1, x2 = max(0, min(frame_width, x1)), max(0, min(frame_width, x2))
            y1, y2 = max(0, y1), max(0, y2)
            if frame_height is not None:
                y1, y2 = max(0, min(frame_height, y1)), max(0, min(frame_height, y2))
            if x2 <= x1 or y2 <= y1:
                logger.warning("DetectionManager | ignoring degenerate or out-of-frame box")
                continue
            key = (det.label.strip().casefold(), x1, y1, x2, y2)
            if key in seen:
                continue
            seen.add(key)

            center_x = (x1 + x2) // 2
            center_y = (y1 + y2) // 2
            width = x2 - x1
            height = y2 - y1
            area = width * height

            if center_x < left_boundary:
                region = "LEFT"
            elif center_x < right_boundary:
                region = "CENTER"
            else:
                region = "RIGHT"

            # Fix: Using imported OBJECT_PRIORITIES constant lookup
            priority = OBJECT_PRIORITIES.get(det.label.lower(), 0)

            enriched.append(replace(
                det,
                label=det.label.strip(),
                confidence=confidence,
                bbox=BoundingBox(x1, y1, x2, y2),
                center_x=center_x,
                center_y=center_y,
                width=width,
                height=height,
                area=area,
                region=region,
                priority=priority,
                detection_provenance=detection_provenance,
                detection_source=detection_source or det.detection_source,
                class_id=class_id,
                frame_index=frame_index,
                frame_timestamp=frame_timestamp,
            ))

        # Sort by priority (highest first)
        enriched.sort(key=lambda d: d.priority, reverse=True)

        return enriched
