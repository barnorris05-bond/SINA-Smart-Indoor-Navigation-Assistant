"""
tests/test_audio_provenance.py

A simulated distance must be speakable in a synthetic demo, but never on a
live camera where it would sound like a real measurement.
"""

from audio.message_builder import build_message
from navigation.navigator import NavigationDecision
from navigation.navigation_types import NavigationAction
from vision.object_detector import BoundingBox, DetectedObject


def _decision(provenance: str) -> NavigationDecision:
    trigger = DetectedObject(
        label="person",
        confidence=0.9,
        bbox=BoundingBox(10, 10, 100, 200),
        region="CENTER",
        distance=1.2,
        distance_provenance=provenance,
    )
    return NavigationDecision(NavigationAction.STOP, "person ahead", trigger=trigger)


def test_synthetic_runs_speak_the_simulated_distance():
    text, _ = build_message(_decision("SIMULATED"))
    assert "1" in text and "meter" in text


def test_live_runs_do_not_speak_a_simulated_distance():
    text, _ = build_message(_decision("SIMULATED"), speak_simulated_distance=False)
    assert "meter" not in text
    assert text.strip()                       # still a usable instruction


def test_live_runs_still_speak_a_measured_distance():
    text, _ = build_message(_decision("MEASURED"), speak_simulated_distance=False)
    assert "meter" in text
