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
import math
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
        stale_after_s: float = 2.0,
    ) -> None:
        import time
        self._clock = clock or time.time
        self._stale_after_s = float(stale_after_s)
        self._model_id = model_id
        self._scale_path = Path(scale_path or MONOCULAR_SCALE_PATH)
        self._predictor = predictor
        self._pipe = None
        self._latest_rgb: Optional[np.ndarray] = None
        self._latest_depth_map: Optional[np.ndarray] = None
        self._latest_timestamp: float = 0.0
        self._latest_received_at: Optional[float] = None
        self._prediction_attempted = False
        self._load_error: Optional[str] = None
        self._prediction_error: Optional[str] = None
        self._scale_error: Optional[str] = None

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
                    if not math.isfinite(self._scale) or self._scale <= 0:
                        raise ValueError("scale must be a finite positive number")
            except Exception as exc:
                self._scale_error = str(exc)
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
        self._latest_received_at = None

    @property
    def is_calibrated(self) -> bool:
        return self._calibrated

    @property
    def scale(self) -> float:
        return self._scale

    def ingest(self, frame: Any) -> None:
        """FrameConsumer hook called on each input frame."""
        if hasattr(frame, "image") and frame.image is not None:
            image = np.asarray(frame.image)
            if image.ndim != 3 or image.shape[2] != 3 or not image.size:
                self._latest_rgb = None
                self._latest_depth_map = None
                self._latest_received_at = None
                self._prediction_attempted = True
                self._prediction_error = "frame must be a non-empty three-channel image"
                return
            self._latest_rgb = image
            self._latest_timestamp = float(getattr(frame, "timestamp", self._clock()))
            self._latest_received_at = self._clock()
            # Invalidate cached depth map until next query or compute
            self._latest_depth_map = None
            self._prediction_attempted = False
            self._prediction_error = None

    def _ensure_depth_map(self) -> Optional[np.ndarray]:
        if self._latest_depth_map is not None:
            return self._latest_depth_map
        if self._prediction_attempted or self._latest_rgb is None or self._scale_error:
            return None
        self._prediction_attempted = True

        # Custom injectable predictor
        try:
            if self._predictor is not None:
                raw_depth = self._predictor(self._latest_rgb)
            else:
                if self._pipe is None:
                    try:
                        from transformers import pipeline
                        import torch
                        device = 0 if torch.cuda.is_available() else -1
                        self._pipe = pipeline(
                            task="depth-estimation",
                            model=self._model_id,
                            device=device,
                            model_kwargs={"local_files_only": True},
                        )
                    except Exception as exc:
                        self._load_error = str(exc)
                        logger.error(
                            f"MonocularDepthProvider: failed to load model "
                            f"{self._model_id}: {exc}"
                        )
                        return None
                from PIL import Image
                rgb = self._latest_rgb[..., ::-1]
                result = self._pipe(Image.fromarray(rgb))
                if not isinstance(result, dict) or "depth" not in result:
                    raise ValueError("model output must contain a depth map")
                raw_depth = result["depth"]

            depth = np.asarray(raw_depth, dtype=np.float32)
            if depth.ndim != 2 or not depth.size:
                raise ValueError("depth output must be a non-empty 2-D map")
            valid = np.isfinite(depth) & (depth > 0.05)
            if not np.any(valid):
                raise ValueError("depth output contains no finite positive values")
            depth = depth * self._scale
            if not np.isfinite(depth[valid]).all():
                raise ValueError("scaled depth output contains non-finite values")
            self._latest_depth_map = depth
            self._prediction_error = None
            return self._latest_depth_map
        except Exception as exc:
            self._prediction_error = str(exc)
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

        received_at = self._latest_received_at
        if received_at is None or timestamp - received_at > self._stale_after_s:
            return DepthMeasurement(
                distance_m=None,
                provenance=DistanceProvenance.STALE,
                source=self.name,
                reason="monocular frame is stale",
                timestamp=received_at or timestamp,
            )

        depth_map = self._ensure_depth_map()
        if depth_map is None:
            return DepthMeasurement(
                distance_m=None,
                provenance=DistanceProvenance.UNAVAILABLE,
                source=self.name,
                reason=self._load_error or self._prediction_error or self._scale_error
                or "no monocular depth map available",
                timestamp=timestamp,
            )

        H, W = depth_map.shape[:2]
        x1, y1, x2, y2 = bbox
        if frame_shape and len(frame_shape) >= 2:
            frame_h, frame_w = frame_shape[:2]
            if frame_h <= 0 or frame_w <= 0:
                return DepthMeasurement(
                    distance_m=None, provenance=DistanceProvenance.UNAVAILABLE,
                    source=self.name, reason="invalid source frame dimensions",
                    timestamp=timestamp,
                )
            x1, x2 = x1 * W / frame_w, x2 * W / frame_w
            y1, y2 = y1 * H / frame_h, y2 * H / frame_h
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
                timestamp=timestamp,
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

    def health(self) -> dict:
        """Current provider state; absent or invalid model output is explicit."""
        if self._scale_error:
            status, error = "UNAVAILABLE", self._scale_error
        elif self._load_error:
            status, error = "UNAVAILABLE", self._load_error
        elif self._prediction_error:
            status, error = "UNAVAILABLE", self._prediction_error
        elif self._latest_depth_map is not None:
            status, error = "ESTIMATED", None
        elif self._latest_rgb is None:
            status, error = "UNAVAILABLE", "no monocular frame ingested"
        else:
            status, error = "PENDING", None
        return {
            "provider": self.name,
            "status": status,
            "model_id": self._model_id,
            "calibrated": self._calibrated,
            "error": error,
        }
