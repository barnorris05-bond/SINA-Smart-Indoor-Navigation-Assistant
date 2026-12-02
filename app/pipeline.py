"""
app/pipeline.py

SinaPipeline: the per-frame processing chain extracted from main.py.

    detector -> DetectionManager -> ObjectTracker -> DistanceFusion
             -> MotionEstimator -> RiskEstimator -> TemporalNavigator -> Audio

Component order mirrors the original main.py and evaluation/replay.py.
The pipeline depends only on the ObjectDetector and DepthProvider
interfaces plus Frame objects, so it runs identically on synthetic
input, recorded video and live OAK-D. It imports neither OpenCV nor
DepthAI.
"""

import time
from dataclasses import dataclass, field
from typing import List, Optional

from audio.audio_manager import AudioManager, Announcement
from camera.device import Frame, FrameConsumer
from depth.provider import DepthProvider
from navigation.distance_navigator import DistanceNavigator
from navigation.navigator import NavigationDecision
from navigation.risk_estimator import RiskEstimator
from navigation.temporal_navigator import TemporalNavigator
from navigation.navigation_types import NavigationAction
from vision.detection_manager import DetectionManager
from vision.distance_fusion import DistanceFusion
from vision.motion_estimator import MotionEstimator
from vision.object_detector import DetectedObject, ObjectDetector
from vision.object_tracker import ObjectTracker
from utils.logger import logger


class FrameClock:
    """Deterministic clock driven by frame timestamps (non-live sources)."""

    def __init__(self, start: float = 0.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def set(self, t: float) -> None:
        self.t = float(t)


@dataclass
class FrameResult:
    index: int
    timestamp: float
    detections: List[DetectedObject]
    decision: NavigationDecision
    announcements: List[Announcement] = field(default_factory=list)
    detection_provenance: str = "UNAVAILABLE"
    detection_status: str = "UNAVAILABLE"
    detection_source: str = "unknown"
    inference_ms: Optional[float] = None
    processing_ms: Optional[float] = None
    captured_at: Optional[float] = None
    model_status: Optional[str] = None


class SinaPipeline:
    def __init__(
        self,
        detector: ObjectDetector,
        provider: DepthProvider,
        audio: AudioManager,
        clock=time.time,
        recorder=None,
    ) -> None:
        self.detector = detector
        self.provider = provider
        self.audio = audio
        self.clock = clock
        # Optional session recorder (app/recording.py, --record PATH).
        # Duck-typed: capture(frame_id, timestamp, detections, decision).
        self.recorder = recorder

        self.manager = DetectionManager()
        self.tracker = ObjectTracker()
        self.fusion = DistanceFusion(provider, clock=clock)
        self.motion = MotionEstimator(clock=clock)
        self.risk = RiskEstimator()
        self.navigator = TemporalNavigator(DistanceNavigator())
        self.frames_processed = 0
        self.model_status: Optional[str] = None
        self.model_error: Optional[str] = None

    # -- lifecycle -----------------------------------------------------

    def start(self) -> None:
        if getattr(self.detector, "provenance", "UNAVAILABLE") == "MODEL":
            try:
                self.detector.load_model()
                self.model_status = "AVAILABLE"
            except Exception as exc:
                self.model_error = f"{type(exc).__name__}: {exc}"
                self.model_status = (
                    "MISSING"
                    if "not found" in str(exc).casefold() or "missing" in str(exc).casefold()
                    else "INITIALIZATION_FAILED"
                )
                logger.error(
                    f"Pipeline | model-backed detection unavailable "
                    f"({self.model_status}): {self.model_error}"
                )
        else:
            self.detector.load_model()
        self.fusion.start()
        self.audio.start()

    def stop(self) -> None:
        self.audio.shutdown()
        self.fusion.stop()

    # -- per frame -----------------------------------------------------

    def process(self, frame: Frame) -> FrameResult:
        processing_started = time.perf_counter()
        if hasattr(self.clock, "set"):
            self.clock.set(frame.timestamp)

        # Components that need more than pixels (synthetic truth/depth map).
        for part in (self.detector, self.provider):
            if isinstance(part, FrameConsumer):
                part.ingest(frame)

        height, width = frame.shape
        before = self.audio.announcement_count

        detector_provenance = str(getattr(self.detector, "provenance", "UNAVAILABLE"))
        detector_source = str(getattr(self.detector, "source_id", type(self.detector).__name__))
        inference_ms = None
        model_provenance = detector_provenance == "MODEL"
        if model_provenance and self.model_status in ("MISSING", "INITIALIZATION_FAILED"):
            raw = []
            detector_provenance = "UNAVAILABLE"
        else:
            inference_started = time.perf_counter()
            try:
                raw = self.detector.detect(frame.image)
                if not isinstance(raw, list):
                    raise RuntimeError(
                        f"detector {type(self.detector).__name__} returned "
                        f"{type(raw).__name__}, expected a list of detections"
                    )
                if model_provenance:
                    self.model_status = "AVAILABLE"
                    self.model_error = None
            except Exception as exc:
                if not model_provenance:
                    raise
                self.model_error = f"{type(exc).__name__}: {exc}"
                self.model_status = (
                    "MISSING"
                    if "not found" in str(exc).casefold() or "missing" in str(exc).casefold()
                    else "INITIALIZATION_FAILED"
                )
                logger.error(
                    f"Pipeline | model inference unavailable "
                    f"({self.model_status}): {self.model_error}"
                )
                raw = []
                detector_provenance = "UNAVAILABLE"
            inference_ms = (time.perf_counter() - inference_started) * 1000.0
        detections = self.manager.process(
            raw,
            width,
            height,
            frame_index=frame.index,
            frame_timestamp=frame.timestamp,
            detection_provenance=detector_provenance,
            detection_source=detector_source,
        )
        detections = self.tracker.update(detections)
        self.fusion.update()
        detections = self.fusion.fuse(detections, (height, width))
        detections = self.motion.update(detections)
        detections = self.risk.update(detections)
        decision = self.navigator.decide(detections)
        detection_status = (
            "UNAVAILABLE" if detector_provenance == "UNAVAILABLE"
            else "ACTIVE" if detections
            else "FILTERED" if raw
            else "EMPTY"
        )
        unassessed = detection_status in ("UNAVAILABLE", "FILTERED") or (
            detection_status == "EMPTY"
            and detector_provenance in ("MODEL", "HEURISTIC")
        )
        if unassessed:
            reason = (
                (
                    f"Model unavailable ({self.model_status}): {self.model_error}. "
                    "No navigation assessment."
                    if self.model_error
                    else "Detection unavailable; no navigation assessment."
                )
                if detection_status == "UNAVAILABLE"
                else (
                    "No detections; path clearance is not established."
                    if detection_status == "EMPTY"
                    else "Detections were filtered as invalid or low-confidence; "
                         "no navigation assessment."
                )
            )
            decision = NavigationDecision(
                NavigationAction.SLOW_DOWN,
                reason,
                priority=0,
            )
        self.audio.update(decision)

        if self.recorder is not None:
            self.recorder.capture(frame.index, frame.timestamp,
                                  detections, decision)

        new = self.audio.announcement_count - before
        announcements = list(self.audio.recent)[-new:] if new > 0 else []
        self.frames_processed += 1
        return FrameResult(
            frame.index,
            frame.timestamp,
            detections,
            decision,
            announcements,
            detection_provenance=detector_provenance,
            detection_status=detection_status,
            detection_source=detector_source,
            inference_ms=inference_ms,
            processing_ms=(time.perf_counter() - processing_started) * 1000.0,
            captured_at=frame.captured_at,
            model_status=self.model_status,
        )
