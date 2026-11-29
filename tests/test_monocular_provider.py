"""
tests/test_monocular_provider.py

Tests for MonocularDepthProvider (Phase 14 / Wave 3).
"""

from unittest.mock import MagicMock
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
