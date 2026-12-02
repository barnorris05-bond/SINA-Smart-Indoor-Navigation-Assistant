"""
tests/test_monocular_provider.py

Tests for MonocularDepthProvider (Phase 14 / Wave 3).
"""

from unittest.mock import MagicMock
from types import SimpleNamespace
import sys
import numpy as np
import pytest

from depth.monocular_provider import MonocularDepthProvider
from depth.provider import DistanceProvenance
from depth.provider_factory import build_provider, PROVIDER_KINDS


def test_monocular_in_provider_kinds():
    assert "monocular" in PROVIDER_KINDS
    p = build_provider("monocular")
    assert p.name == "monocular"
    assert p.scale == 1.0


def test_monocular_measurement_with_mock_predictor():
    def fake_predictor(rgb: np.ndarray) -> np.ndarray:
        # Uniform 2.0 m depth
        H, W = rgb.shape[:2]
        return np.full((H, W), 2.0, dtype=np.float32)

    prov = MonocularDepthProvider(predictor=fake_predictor)
    frame_mock = MagicMock()
    frame_mock.image = np.zeros((480, 640, 3), dtype=np.uint8)
    frame_mock.timestamp = 100.0

    prov.ingest(frame_mock)

    m = prov.get_measurement(bbox=(100, 100, 300, 300), frame_shape=(480, 640))
    assert m.usable is True
    assert m.provenance == DistanceProvenance.ESTIMATED
    assert pytest.approx(m.distance_m, rel=0.01) == 2.0


def test_monocular_measurement_unavailable_when_no_frame():
    prov = MonocularDepthProvider()
    m = prov.get_measurement(bbox=(10, 10, 50, 50), frame_shape=(480, 640))
    assert m.usable is False
    assert m.provenance == DistanceProvenance.UNAVAILABLE


def test_missing_model_never_falls_back_to_assumed_object_dimensions(monkeypatch):
    pipeline_kwargs = {}

    def fail_to_load(**kwargs):
        pipeline_kwargs.update(kwargs)
        raise OSError("model not cached")

    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(pipeline=fail_to_load))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        cuda=SimpleNamespace(is_available=lambda: False)
    ))
    prov = MonocularDepthProvider(model_id="authorized-indoor-model")
    frame = SimpleNamespace(image=np.zeros((480, 640, 3), dtype=np.uint8), timestamp=100.0)
    prov.ingest(frame)

    measurement = prov.get_measurement((200, 100, 400, 400), (480, 640), label="person")

    assert measurement.distance_m is None
    assert measurement.provenance == DistanceProvenance.UNAVAILABLE
    assert "model not cached" in measurement.reason
    assert prov.health()["status"] == "UNAVAILABLE"
    assert pipeline_kwargs["model_kwargs"] == {"local_files_only": True}


@pytest.mark.parametrize("output", [
    np.zeros((2, 4, 5), dtype=np.float32),
    np.full((4, 5), np.nan, dtype=np.float32),
    np.full((4, 5), -1.0, dtype=np.float32),
])
def test_invalid_predictor_output_is_unavailable(output):
    prov = MonocularDepthProvider(predictor=lambda image: output)
    prov.ingest(SimpleNamespace(image=np.zeros((8, 10, 3), dtype=np.uint8), timestamp=100.0))

    measurement = prov.get_measurement((1, 1, 8, 7), (8, 10))

    assert measurement.distance_m is None
    assert measurement.provenance == DistanceProvenance.UNAVAILABLE
    assert measurement.reason


def test_monocular_measurement_rejects_stale_frame():
    now = [100.0]
    prov = MonocularDepthProvider(
        predictor=lambda image: np.full(image.shape[:2], 2.0, dtype=np.float32),
        clock=lambda: now[0],
        stale_after_s=1.0,
    )
    prov.ingest(SimpleNamespace(image=np.zeros((8, 10, 3), dtype=np.uint8), timestamp=100.0))
    now[0] = 101.1

    measurement = prov.get_measurement((1, 1, 8, 7), (8, 10))

    assert measurement.distance_m is None
    assert measurement.provenance == DistanceProvenance.STALE
