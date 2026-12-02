"""Offline tests for app/telemetry.py + --telemetry-port (loopback only)."""
import json
import socket
import urllib.request

import pytest

from app.cli import CliError, build_parser, main, plan_run
from app.pipeline import FrameResult
from app.telemetry import TelemetryPublisher, depth_coverage
from audio.audio_manager import Announcement
from navigation.navigator import NavigationDecision
from navigation.navigation_types import NavigationAction
from simulation.scenarios import get_scenario
from simulation.source import SyntheticSource
from vision.object_detector import BoundingBox, DetectedObject


# ----------------------------------------------------------------- helpers

class FakeAudio:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled


def detection(label="person", distance=0.9, region="CENTER", track_id=7,
              closing=0.4):
    return DetectedObject(
        label=label, confidence=0.9, bbox=BoundingBox(10, 20, 110, 220),
        region=region, distance=distance,
        distance_provenance="SIMULATED" if distance is not None else "UNAVAILABLE",
        closing_rate_mps=closing, track_id=track_id,
    )


def result(detections=None, announcements=(), index=5, action=NavigationAction.STOP,
           reason="person 0.9 m ahead", model_status=None):
    return FrameResult(
        index=index, timestamp=1000.5,
        detections=list(detections or []),
        decision=NavigationDecision(action, reason),
        announcements=list(announcements),
        model_status=model_status,
    )


@pytest.fixture()
def publisher():
    pub = TelemetryPublisher(scenario="approaching_person",
                             depth_provider="mock", port=0)
    pub.start()
    yield pub
    pub.stop()


def _url(pub, path):
    return f"http://127.0.0.1:{pub.port}{path}"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


# ----------------------------------------------------------------- frame mapping

def test_publishes_one_frame_per_result(publisher):
    frame = publisher.publish(result([detection()]))

    assert frame is publisher.last_frame
    assert publisher.frames_published == 1
    assert frame["seq"] == 0                     # monotonic publish counter
    assert frame["scenario"] == "approaching_person"
    assert frame["depth_provider"] == "mock"
    assert frame["provenance"] == "SIMULATED"
    assert frame["coverage"] == 0.0          # no depth frame was supplied
    assert frame["decision"] == "STOP"
    assert frame["reason"] == "person 0.9 m ahead"
    assert frame["audio_muted"] is False
    assert frame["alert"] is None
    assert frame["obstacles"] == [{
        "id": 7, "label": "person", "region": "CENTER",
        "distance_m": 0.9, "closing_mps": 0.4,
        "distance_provenance": "SIMULATED",
        "confidence": 0.9, "detection_provenance": "UNAVAILABLE",
        "track_id": 7, "bbox": [10, 20, 110, 220],
    }]
    assert frame["model_status"] == "UNAVAILABLE"


def test_model_status_is_carried_to_telemetry_without_claiming_detection(publisher):
    frame = publisher.publish(result(model_status="MISSING"))

    assert frame["model_status"] == "MISSING"


def test_genuine_objects_remain_visible_without_distance(publisher):
    frame = publisher.publish(result([
        detection(track_id=1),
        detection(label="chair", distance=None, region="LEFT", track_id=None),
    ]))
    assert [o["label"] for o in frame["obstacles"]] == ["person", "chair"]
    assert "distance_m" not in frame["obstacles"][1]
    assert frame["obstacles"][1]["distance_provenance"] == "UNAVAILABLE"


def test_unknown_region_falls_back_to_center(publisher):
    frame = publisher.publish(result([detection(region="BEHIND")]))
    assert frame["obstacles"][0]["region"] == "CENTER"


def test_alert_is_the_latest_announcement(publisher):
    frame = publisher.publish(result(announcements=[
        Announcement(1.0, "STOP", "Stop."),
        Announcement(2.0, "SLOW_DOWN", "Slow down."),
    ]))
    assert frame["alert"] == "Slow down."


def test_obstacle_carries_risk_and_ttc_when_known(publisher):
    det = detection()
    det.risk_level = "HIGH"
    det.risk_ttc_s = 1.8
    frame = publisher.publish(result([det]))
    assert frame["obstacles"][0]["risk_level"] == "HIGH"
    assert frame["obstacles"][0]["ttc_s"] == 1.8


def test_coverage_is_zero_without_a_depth_frame():
    # No depth image means no usable depth: never a fabricated 100%.
    assert depth_coverage(None) == 0.0

    class Broken:
        def get_frame(self):
            raise RuntimeError("provider exploded")

    assert depth_coverage(Broken()) == 0.0


def test_root_provenance_follows_depth_not_the_camera(publisher):
    assert publisher.publish(result())["provenance"] == "SIMULATED"

    class Live:
        is_live = True
        name = "webcam:0"
        fps = 30.0

    pub = TelemetryPublisher(scenario="__external__", depth_provider="mock",
                             port=0, source=Live(), source_label="webcam:0")
    try:
        frame = pub.publish(result())
        # A real camera frame must never promote mock depth.
        assert frame["provenance"] == "SIMULATED"
        assert frame["camera_provenance"] == "REAL"
        assert frame["depth_provenance"] == "SIMULATED"
    finally:
        pub.stop()


def test_motion_detector_is_labelled_heuristic_not_model_backed():
    from dataclasses import replace
    from vision.motion_detector import MotionObstacleDetector

    det = detection()
    det.detection_provenance = "HEURISTIC"
    pub = TelemetryPublisher(
        scenario="approaching_person",
        depth_provider="mock",
        detector=MotionObstacleDetector(),
    )
    try:
        frame = pub.publish(replace(
            result([det]),
            detection_provenance="HEURISTIC",
            detection_status="ACTIVE",
        ))
        assert frame["detector_provenance"] == "HEURISTIC"
        assert frame["detection_status"] == "ACTIVE"
        assert frame["obstacles"][0]["detection_provenance"] == "HEURISTIC"
    finally:
        pub.stop()


def test_missing_monocular_model_reports_depth_unavailable():
    class MissingMonocular:
        def get_frame(self):
            return None

        def health(self):
            return {"status": "UNAVAILABLE", "error": "missing model"}

    pub = TelemetryPublisher(
        scenario="approaching_person",
        depth_provider="monocular",
        provider=MissingMonocular(),
    )
    try:
        frame = pub.publish(result())
        assert frame["provenance"] == "UNAVAILABLE"
        assert frame["depth_provenance"] == "UNAVAILABLE"
        assert frame["coverage"] == 0.0
    finally:
        pub.stop()


def test_empty_model_frame_reports_active_model_without_objects():
    from dataclasses import replace
    from vision.onnx_detector import ONNXDetector

    pub = TelemetryPublisher(
        scenario="approaching_person",
        depth_provider="mock",
        detector=ONNXDetector(),
    )
    try:
        frame = pub.publish(replace(
            result(),
            detection_provenance="MODEL",
            detection_status="EMPTY",
        ))
        assert frame["detector_provenance"] == "MODEL"
        assert frame["detection_status"] == "EMPTY"
        assert frame["obstacles"] == []
    finally:
        pub.stop()


# ----------------------------------------------------------------- controls

def test_audio_mute_control_applies_on_the_next_frame():
    audio = FakeAudio()
    pub = TelemetryPublisher(scenario="approaching_person", depth_provider="mock",
                             port=0, audio=audio)
    try:
        pub.publish(result())
        assert pub.last_frame["audio_muted"] is False

        pub.on_control({"audio_muted": True})
        pub.publish(result(index=6))
        assert audio.enabled is False
        assert pub.last_frame["audio_muted"] is True

        pub.on_control({"audio_muted": False})
        pub.publish(result(index=7))
        assert audio.enabled is True
        assert pub.last_frame["audio_muted"] is False
    finally:
        pub.stop()


def test_scenario_control_switches_the_source_and_keeps_the_clock_monotonic():
    source = SyntheticSource(get_scenario("mixed"))
    source.open()
    try:
        played = [source.read() for _ in range(5)]
        pub = TelemetryPublisher(scenario="mixed", depth_provider="mock",
                                 port=0, source=source)
        try:
            pub.on_control({"scenario": "corridor_clear"})
            pub.publish(result())
            assert source.scenario.name == "corridor_clear"
            assert pub.scenario == "corridor_clear"
            assert pub.last_frame["scenario"] == "corridor_clear"

            nxt = source.read()
            assert nxt is not None
            assert nxt.timestamp >= played[-1].timestamp
        finally:
            pub.stop()
    finally:
        source.close()


def test_depth_provider_control_is_ignored_mid_run():
    pub = TelemetryPublisher(scenario="approaching_person", depth_provider="mock",
                             port=0)
    try:
        pub.on_control({"depth_provider": "oak"})
        pub.publish(result())
        assert pub.last_frame["depth_provider"] == "mock"
    finally:
        pub.stop()


def test_switch_to_rejects_a_different_frame_size():
    from simulation.scenarios import Scenario, ScenarioError

    source = SyntheticSource(get_scenario("mixed"))
    with pytest.raises(ScenarioError):
        source.switch_to(Scenario(name="tiny", num_frames=10, width=64, height=48))


# ----------------------------------------------------------------- HTTP surface

def test_stream_replays_the_last_frame(publisher):
    publisher.publish(result())
    with urllib.request.urlopen(_url(publisher, "/telemetry"), timeout=5) as r:
        assert r.headers["Content-Type"].startswith("text/event-stream")
        line = r.readline().decode("utf-8")
    assert line.startswith("data: ")
    assert json.loads(line[len("data: "):])["seq"] == 0


def test_post_control_over_http(publisher):
    req = urllib.request.Request(
        _url(publisher, "/control"),
        data=json.dumps({"audio_muted": True}).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        assert r.status == 200
        assert json.loads(r.read())["audio_muted"] is True


def test_health(publisher):
    with urllib.request.urlopen(_url(publisher, "/health"), timeout=5) as r:
        assert json.loads(r.read()) == {"ok": True}


# ----------------------------------------------------------------- CLI

def _plan(*argv):
    return plan_run(build_parser().parse_args(list(argv)))


def test_telemetry_is_off_by_default():
    assert _plan().telemetry_port == 0


def test_telemetry_port_is_planned():
    plan = _plan("--telemetry-port", "8765", "--scenario", "mixed")
    assert plan.telemetry_port == 8765
    assert plan.scenario.name == "mixed"


@pytest.mark.parametrize("argv", [
    ("--telemetry-port", "-1"),
    ("--telemetry-port", "70000"),
])
def test_telemetry_port_rejects_unsupported_runs(argv):
    with pytest.raises(CliError):
        _plan(*argv)


def test_main_serves_frames_and_stops_cleanly():
    """End to end through the real CLI loop (headless, offline, no audio)."""
    port = _free_port()
    code = main([
        "--scenario", "corridor_clear", "--headless", "--no-audio", "--quiet",
        "--max-frames", "3", "--telemetry-port", str(port),
    ])
    assert code == 0
    # The listener is gone once the run returns.
    with pytest.raises(Exception):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1)
