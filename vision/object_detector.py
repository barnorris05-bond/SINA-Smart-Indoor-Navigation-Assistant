"""
vision/object_detector.py
Abstract base class for object detectors with tracking telemetry support.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional
import numpy as np


@dataclass
class BoundingBox:
    x1: int
    y1: int
    x2: int
    y2: int


@dataclass
class DetectedObject:
    label: str
    confidence: float
    bbox: BoundingBox
    
    # Navigation metadata
    center_x: int = 0
    center_y: int = 0
    region: str = "CENTER"  # LEFT, CENTER, RIGHT
    width: int = 0
    height: int = 0
    area: int = 0
    priority: int = 0
    distance: Optional[float] = None
    # Distance provenance (Phase B): how `distance` came to exist.
    # One of "MEASURED" | "SIMULATED" | "UNAVAILABLE" | "STALE".
    # SIMULATED values are mock data and must never be read as real.
    distance_provenance: str = "UNAVAILABLE"
    distance_source: Optional[str] = None  # provider id, e.g. "mock_scenario"
    detection_provenance: str = "UNAVAILABLE"
    detection_source: Optional[str] = None
    class_id: Optional[int] = None
    frame_index: Optional[int] = None
    frame_timestamp: Optional[float] = None
    
    # Motion / approach estimation (Phase 6): stamped by MotionEstimator.
    # motion_provenance is MEASURED only when ALL contributing history
    # samples are MEASURED; any SIMULATED input marks the estimate
    # SIMULATED (simulated speed can never claim to be real).
    motion_state: Optional[str] = None          # APPROACHING|STATIONARY|RECEDING|UNKNOWN
    closing_rate_mps: Optional[float] = None    # + = distance decreasing (approaching)
    motion_provenance: Optional[str] = None     # MEASURED|SIMULATED|UNAVAILABLE

    # Risk estimation (Phase 7): stamped by RiskEstimator. Additive
    # annotation only - navigation/audio do not consume it until the
    # temporal-navigation phase. risk_reasons is auditable evidence.
    risk_level: Optional[str] = None            # LOW|MEDIUM|HIGH|CRITICAL
    risk_reasons: Optional[List[str]] = None
    risk_ttc_s: Optional[float] = None          # estimated TTC (None = not trustworthy)
    risk_provenance: Optional[str] = None       # MEASURED|SIMULATED|UNAVAILABLE

    # Object Tracking Integration Hook
    track_id: Optional[int] = None  # None indicates tracking inactive or unassigned
    fused_ttc_s: Optional[float] = None  # Fused Kalman depth rate + looming TTC (Phase 15)


class ObjectDetector(ABC):
    """Abstract base class for all object detectors."""

    provenance = "UNAVAILABLE"
    source_id = "unknown"

    @abstractmethod
    def load_model(self) -> None:
        """Load the detection model."""
        pass

    @abstractmethod
    def detect(self, frame: np.ndarray) -> List[DetectedObject]:
        """Detect objects in RGB frame."""
        pass
