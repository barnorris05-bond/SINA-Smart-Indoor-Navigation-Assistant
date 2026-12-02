import pytest

from app.pipeline import FrameClock, SinaPipeline
from audio.audio_manager import build_audio_manager
from depth.provider import DepthMeasurement, DepthProvider, DistanceProvenance
from navigation.navigation_types import NavigationAction
from simulation.scenarios import get_scenario
from simulation.source import SyntheticSource
from simulation.stubs import SyntheticDepthProvider
from vision.detection_manager import DetectionManager
from vision.distance_fusion import DistanceFusion
from vision.object_detector import BoundingBox, DetectedObject
from vision.object_detector import ObjectDetector


def test_detection_manager_rejects_invalid_outputs_and_preserves_metadata():
    tracked = DetectedObject(
        "person", 0.9, BoundingBox(-5, 10, 30, 60),
        track_id=8, risk_level="HIGH", distance=1.2, class_id=0,
    )
    invalid = [
        DetectedObject("bad", float("nan"), BoundingBox(0, 0, 10, 10)),
        DetectedObject("bad", 1.2, BoundingBox(0, 0, 10, 10)),
        DetectedObject("bad", 0.9, BoundingBox(20, 10, 5, 30)),
        DetectedObject("bad", 0.9, BoundingBox(0, 0, 10, 10), class_id=-1),
        DetectedObject("", 0.9, BoundingBox(0, 0, 10, 10)),
        object(),
    ]

    results = DetectionManager().process(
        [tracked, *invalid, DetectedObject(
            "person", 0.8, BoundingBox(0, 10, 30, 60)
        )],
        frame_width=100,
        frame_height=80,
        frame_index=42,
        frame_timestamp=12.5,
        detection_provenance="MODEL",
        detection_source="onnx",
    )

    assert len(results) == 1
    result = results[0]
    assert result.bbox == BoundingBox(0, 10, 30, 60)
    assert result.track_id == 8
    assert result.risk_level == "HIGH"
    assert result.frame_index == 42
    assert result.frame_timestamp == 12.5
    assert result.detection_provenance == "MODEL"
    assert result.detection_source == "onnx"
    assert result.class_id == 0


def test_estimated_distances_are_smoothed_only_across_consecutive_track_observations():
    class Estimates(DepthProvider):
        def __init__(self):
            self.values = iter((2.0, 4.0, 4.0))

        @property
        def name(self):
            return "fixture"

        def start(self):
            pass

        def stop(self):
            pass

        def get_measurement(self, bbox, frame_shape, label=None, now=None):
            return DepthMeasurement(
                next(self.values), DistanceProvenance.ESTIMATED, self.name,
                timestamp=now,
            )

    fusion = DistanceFusion(Estimates(), clock=lambda: 100.0)

    def observation():
        return DetectedObject(
            "person", 0.9, BoundingBox(10, 10, 40, 60), track_id=1
        )

    first = fusion.fuse([observation()], (80, 100))[0]
    second = fusion.fuse([observation()], (80, 100))[0]
    fusion.fuse([], (80, 100))
    after_gap = fusion.fuse([observation()], (80, 100))[0]

    assert first.distance == pytest.approx(2.0)
    assert second.distance == pytest.approx(3.0)
    assert after_gap.distance == pytest.approx(4.0)


def test_unavailable_measurement_clears_a_prefilled_detector_distance():
    class Unavailable(DepthProvider):
        @property
        def name(self):
            return "missing"

        def start(self):
            pass

        def stop(self):
            pass

        def get_measurement(self, bbox, frame_shape, label=None, now=None):
            return DepthMeasurement(
                None, DistanceProvenance.UNAVAILABLE, self.name,
                reason="no current estimate", timestamp=now,
            )

    det = DetectedObject(
        "person", 0.9, BoundingBox(0, 0, 10, 20),
        distance=2.5, distance_provenance="ESTIMATED",
    )
    DistanceFusion(Unavailable(), clock=lambda: 100.0).fuse([det], (40, 40))

    assert det.distance is None
    assert det.distance_provenance == "UNAVAILABLE"


def test_non_finite_distance_is_unavailable_not_a_valid_measurement():
    class InvalidDistance(DepthProvider):
        @property
        def name(self):
            return "invalid"

        def start(self):
            pass

        def stop(self):
            pass

        def get_measurement(self, bbox, frame_shape, label=None, now=None):
            return DepthMeasurement(
                float("nan"), DistanceProvenance.MEASURED, self.name, timestamp=now
            )

    det = DetectedObject("person", 0.9, BoundingBox(0, 0, 10, 20))
    DistanceFusion(InvalidDistance(), clock=lambda: 100.0).fuse([det], (40, 40))

    assert det.distance is None
    assert det.distance_provenance == "UNAVAILABLE"


@pytest.mark.parametrize(
    ("load_error", "expected_status"),
    [
        ("YOLO model file not found", "MISSING"),
        ("runtime initialization failed", "INITIALIZATION_FAILED"),
    ],
)
def test_model_initialization_failure_is_visible_and_never_reported_as_detection(
    load_error, expected_status,
):
    class BrokenModel(ObjectDetector):
        provenance = "MODEL"
        source_id = "fixture-model"

        def load_model(self):
            raise RuntimeError(load_error)

        def detect(self, frame):
            raise AssertionError("an uninitialized model must not be retried per frame")

    clock = FrameClock()
    source = SyntheticSource(get_scenario("corridor_clear"))
    source.open()
    pipeline = SinaPipeline(
        BrokenModel(),
        SyntheticDepthProvider(clock=clock),
        build_audio_manager("off", clock=clock),
        clock=clock,
    )
    pipeline.start()
    try:
        result = pipeline.process(source.read())
    finally:
        pipeline.stop()
        source.close()

    assert result.model_status == expected_status
    assert result.detection_provenance == "UNAVAILABLE"
    assert result.detection_status == "UNAVAILABLE"
    assert result.detections == []
    assert result.decision.action == NavigationAction.SLOW_DOWN
    assert load_error in result.decision.reason


def test_model_runtime_error_is_reported_as_unavailable_not_an_empty_detection():
    class BrokenInference(ObjectDetector):
        provenance = "MODEL"
        source_id = "fixture-model"

        def load_model(self):
            pass

        def detect(self, frame):
            raise ValueError("invalid inference tensor")

    clock = FrameClock()
    source = SyntheticSource(get_scenario("corridor_clear"))
    source.open()
    pipeline = SinaPipeline(
        BrokenInference(),
        SyntheticDepthProvider(clock=clock),
        build_audio_manager("off", clock=clock),
        clock=clock,
    )
    pipeline.start()
    try:
        result = pipeline.process(source.read())
    finally:
        pipeline.stop()
        source.close()

    assert result.model_status == "INITIALIZATION_FAILED"
    assert result.detection_provenance == "UNAVAILABLE"
    assert result.detection_status == "UNAVAILABLE"
    assert result.detections == []
    assert "invalid inference tensor" in result.decision.reason
