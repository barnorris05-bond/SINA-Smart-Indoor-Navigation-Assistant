"""
depth/monocular_provider.py

Monocular metric depth estimation provider (Phase 14 / Wave 3).
Wraps an indoor metric depth model (e.g. Depth Anything V2 Indoor Small).
Supports:
- Lazy import of transformers/torch/PIL (offline tests pass with no heavy libs)
- Injectable predictor callable for testing/custom backends
- DistanceProvenance.ESTIMATED tagging on all produced measurements
- Metric scale factor loading from calibration/monocular_scale.json
- Ingestion of Frame objects via FrameConsumer protocol
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Optional, Tuple

import numpy as np

from config.depth_fusion import MONOCULAR_MODEL_ID, MONOCULAR_SCALE_PATH, PERCENTILE_ANCHOR, ROI_HEIGHT_RATIO, ROI_WIDTH_RATIO
from depth.provider import BBox, DepthMeasurement, DepthProvider, DistanceProvenance, FrameShape
from utils.logger import logger


class MonocularDepthProvider(DepthProvider):
    """Monocular depth estimation producing ESTIMATED metric distance."""

    def __init__(
        self,
        predictor: Optional[Callable[[np.ndarray], np.ndarray]] = None,
        model_id: str = MONOCULAR_MODEL_ID,
        scale_path: Optional[Path] = None,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        import time
        self._clock = clock or time.time
        self._model_id = model_id
        self._scale_path = Path(scale_path or MONOCULAR_SCALE_PATH)
        self._predictor = predictor
        self._pipe = None
        self._latest_rgb: Optional[np.ndarray] = None
        self._latest_depth_map: Optional[np.ndarray] = None
        self._latest_timestamp: float = 0.0

        # Load metric scale sidecar
        self._scale = 1.0
        self._calibrated = False
        self._load_scale()

    def _load_scale(self) -> None:
        if self._scale_path.is_file():
            try:
                with open(self._scale_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._scale = float(data.get("scale", 1.0))
                    self._calibrated = bool(data.get("calibrated", False))
            except Exception as exc:
                logger.warning(f"MonocularDepthProvider: failed to load scale from {self._scale_path}: {exc}")

    @property
    def name(self) -> str:
        return "monocular"

    def start(self) -> None:
        """Acquire resources / initialize model if needed."""
        pass

    def stop(self) -> None:
        """Release resources."""
        self._pipe = None
        self._latest_rgb = None
        self._latest_depth_map = None

    @property
    def is_calibrated(self) -> bool:
        return self._calibrated

    @property
    def scale(self) -> float:
        return self._scale

    def ingest(self, frame: Any) -> None:
        """FrameConsumer hook called on each input frame."""
        if hasattr(frame, "image") and frame.image is not None:
            self._latest_rgb = frame.image
            self._latest_timestamp = getattr(frame, "timestamp", self._clock())
            # Invalidate cached depth map until next query or compute
            self._latest_depth_map = None

    def _ensure_depth_map(self) -> Optional[np.ndarray]:
        if self._latest_depth_map is not None:
            return self._latest_depth_map
        if self._latest_rgb is None:
            return None

        # Custom injectable predictor
        if self._predictor is not None:
            raw_depth = self._predictor(self._latest_rgb)
            self._latest_depth_map = raw_depth * self._scale
            return self._latest_depth_map

        # Lazy load pipeline
        if self._pipe is None:
            try:
                from transformers import pipeline
                import torch
                device = 0 if torch.cuda.is_available() else -1
                self._pipe = pipeline(task="depth-estimation", model=self._model_id, device=device)
            except Exception as exc:
                logger.error(f"MonocularDepthProvider: failed to load model {self._model_id}: {exc}")
                return None

        try:
            from PIL import Image
            # Convert BGR to RGB
            rgb = self._latest_rgb[..., ::-1]
            pil_img = Image.fromarray(rgb)
            result = self._pipe(pil_img)
            # pipeline returns dict with 'depth' PIL Image or tensor
            depth_img = result["depth"]
            depth_arr = np.array(depth_img, dtype=np.float32)
            self._latest_depth_map = depth_arr * self._scale
            return self._latest_depth_map
        except Exception as exc:
            logger.error(f"MonocularDepthProvider: depth prediction error: {exc}")
            return None

    def get_frame(self) -> Optional[np.ndarray]:
        """Returns the metric depth map (in meters) for the current frame."""
        return self._ensure_depth_map()

    def get_measurement(
        self,
        bbox: BBox,
        frame_shape: FrameShape,
        label: Optional[str] = None,
        now: Optional[float] = None,
    ) -> DepthMeasurement:
        timestamp = now if now is not None else self._clock()
        if self._latest_rgb is None:
            return DepthMeasurement(
                distance_m=None,
                provenance=DistanceProvenance.UNAVAILABLE,
                source=self.name,
                reason="no monocular frame ingested",
                timestamp=timestamp,
            )

        depth_map = self._ensure_depth_map()
        if depth_map is None:
            # Fallback: pinhole geometric distance estimator when depth map model is absent
            if bbox is not None and frame_shape is not None:
                H_frame = frame_shape[0] if frame_shape[0] > 0 else 480
                x1, y1, x2, y2 = bbox
                box_h = max(10, y2 - y1)
                # Typical indoor object heights in meters
                height_map = {
                    "person": 1.70,
                    "chair": 0.85,
                    "couch": 0.85,
                    "bed": 0.80,
                    "dining table": 0.75,
                    "table": 0.75,
                    "desk": 0.75,
                    "door": 2.00,
                    "bottle": 0.25,
                    "cup": 0.15,
                    "laptop": 0.25,
                    "backpack": 0.50,
                    "suitcase": 0.55,
                    "obstacle": 0.70,
                }
                real_height = height_map.get(label.lower() if label else "obstacle", 0.70)
                # Pinhole focal length assuming standard ~60 deg vertical FOV
                f_y = float(H_frame) / 1.1547
                dist = (f_y * real_height / float(box_h)) * self._scale
                dist = max(0.3, min(12.0, float(dist)))
                return DepthMeasurement(
                    distance_m=round(dist, 2),
                    provenance=DistanceProvenance.ESTIMATED,
                    source=f"{self.name}:pinhole",
                    reason=None,
                    timestamp=timestamp,
                )

            return DepthMeasurement(
                distance_m=None,
                provenance=DistanceProvenance.UNAVAILABLE,
                source=self.name,
                reason="no monocular depth map available",
                timestamp=timestamp,
            )

        H, W = depth_map.shape[:2]
        x1, y1, x2, y2 = bbox
        x1 = max(0, min(W - 1, int(x1)))
        y1 = max(0, min(H - 1, int(y1)))
        x2 = max(x1 + 1, min(W, int(x2)))
        y2 = max(y1 + 1, min(H, int(y2)))

        # Inner-core ROI: centered 50% width x 60% height
        box_w = x2 - x1
        box_h = y2 - y1
        crop_w = max(1, int(box_w * ROI_WIDTH_RATIO))
        crop_h = max(1, int(box_h * ROI_HEIGHT_RATIO))
        cx = (x1 + x2) // 2
        cy = (y1 + y2) // 2
        rx1 = max(0, cx - crop_w // 2)
        ry1 = max(0, cy - crop_h // 2)
        rx2 = min(W, rx1 + crop_w)
        ry2 = min(H, ry1 + crop_h)

        roi = depth_map[ry1:ry2, rx1:rx2]
        valid_pixels = roi[np.isfinite(roi) & (roi > 0.05)]
        if valid_pixels.size == 0:
            return DepthMeasurement(
                distance_m=None,
                provenance=DistanceProvenance.UNAVAILABLE,
                source=self.name,
                reason="no valid depth pixels in ROI",
                timestamp=now,
            )

        # 35th percentile anchor
        p35 = float(np.percentile(valid_pixels, PERCENTILE_ANCHOR))
        # Range-scaled MAD outlier rejection: max(MAD, 0.06 * p35, 0.05 m)
        mad = float(np.median(np.abs(valid_pixels - np.median(valid_pixels))))
        cutoff = max(mad * 2.5, 0.06 * p35, 0.05)
        filtered = valid_pixels[np.abs(valid_pixels - p35) <= cutoff]
        final_dist = float(np.median(filtered)) if filtered.size > 0 else p35

        return DepthMeasurement(
            distance_m=final_dist,
            provenance=DistanceProvenance.ESTIMATED,
            source=self.name,
            reason=None,
            timestamp=timestamp,
        )
