"""
simulation/stubs.py

Hardware-free, ML-free stand-ins that implement the real interfaces:

  TruthDetector        ObjectDetector reporting a synthetic frame's ground truth
  NullDetector         ObjectDetector that never detects anything
  SyntheticDepthProvider  DepthProvider measuring a synthetic depth map

They exist so the REAL pipeline (tracking, fusion, motion, risk,
temporal navigation, audio) runs end-to-end with no YOLO/PyTorch and no
OAK-D. All distances are SIMULATED and labelled as such.
"""

import time
from typing import List, Optional

import numpy as np

from camera.device import Frame
from depth.provider import DepthMeasurement, DepthProvider, DistanceProvenance
from depth.validity import measure_region
from vision.object_detector import BoundingBox, DetectedObject, ObjectDetector


class TruthDetector(ObjectDetector):
    """Reports the ground-truth objects of the most recently ingested Frame."""

    provenance = "SIMULATED"
    source_id = "truth"

    def __init__(self) -> None:
        self._truth = ()

    def load_model(self) -> None:
        return None

    def ingest(self, frame: Frame) -> None:
        self._truth = frame.truth

    def detect(self, frame: np.ndarray) -> List[DetectedObject]:
        return [
            DetectedObject(label=t.label, confidence=t.confidence,
                           bbox=BoundingBox(*t.bbox))
            for t in self._truth
        ]


class NullDetector(ObjectDetector):
    """Detects nothing (pipeline smoke runs / frame-source checks)."""

    provenance = "UNAVAILABLE"
    source_id = "none"

    def load_model(self) -> None:
        return None

    def detect(self, frame: np.ndarray) -> List[DetectedObject]:
        return []


class SyntheticDepthProvider(DepthProvider):
    """
    Measures the synthetic depth map via the SAME robust region logic as
    real depth (depth/validity.measure_region). Provenance is always
    SIMULATED, never MEASURED.
    """

    PROVENANCE = DistanceProvenance.SIMULATED

    def __init__(self, clock=time.time) -> None:
        self._clock = clock
        self._depth: Optional[np.ndarray] = None

    @property
    def name(self) -> str:
        return "synthetic_depthmap"

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def ingest(self, frame: Frame) -> None:
        self._depth = frame.depth_mm

    def get_frame(self) -> Optional[np.ndarray]:
        return self._depth

    def get_measurement(self, bbox, frame_shape, label=None, now=None) -> DepthMeasurement:
        stamp = now if now is not None else self._clock()
        if self._depth is None:
            return self._unavailable("no_depth_frame", stamp)
        stats = measure_region(self._depth, tuple(bbox))
        if not stats.valid:
            return self._unavailable(stats.reason or "invalid_region", stamp)
        return DepthMeasurement(distance_m=stats.distance_m,
                                provenance=self.PROVENANCE, source=self.name,
                                reason=None, timestamp=stamp)

    def _unavailable(self, reason: str, stamp: float) -> DepthMeasurement:
        return DepthMeasurement(distance_m=None,
                                provenance=DistanceProvenance.UNAVAILABLE,
                                source=self.name, reason=reason, timestamp=stamp)

    def health(self) -> dict:
        return {"provider": self.name, "ok": self._depth is not None,
                "note": "SIMULATED synthetic depth map - NOT stereo measurements"}
