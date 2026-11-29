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
from vision.detection_manager import DetectionManager
from vision.distance_fusion import DistanceFusion
from vision.motion_estimator import MotionEstimator
from vision.object_detector import DetectedObject, ObjectDetector
from vision.object_tracker import ObjectTracker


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

    # -- lifecycle -----------------------------------------------------

    def start(self) -> None:
        self.detector.load_model()
        self.fusion.start()
        self.audio.start()

    def stop(self) -> None:
        self.audio.shutdown()
        self.fusion.stop()

    # -- per frame -----------------------------------------------------

    def process(self, frame: Frame) -> FrameResult:
        if hasattr(self.clock, "set"):
            self.clock.set(frame.timestamp)

        # Components that need more than pixels (synthetic truth/depth map).
        for part in (self.detector, self.provider):
            if isinstance(part, FrameConsumer):
                part.ingest(frame)

        height, width = frame.shape
        before = self.audio.announcement_count

        raw = self.detector.detect(frame.image)
        detections = self.manager.process(raw, width)
        detections = self.tracker.update(detections)
        self.fusion.update()
        detections = self.fusion.fuse(detections, (height, width))
        detections = self.motion.update(detections)
        detections = self.risk.update(detections)
        decision = self.navigator.decide(detections)
        self.audio.update(decision)

        if self.recorder is not None:
            self.recorder.capture(frame.index, frame.timestamp,
                                  detections, decision)

        new = self.audio.announcement_count - before
        announcements = list(self.audio.recent)[-new:] if new > 0 else []
        self.frames_processed += 1
        return FrameResult(frame.index, frame.timestamp, detections,
                           decision, announcements)
