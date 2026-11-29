"""
tests/test_wave4_perception.py

Tests for Wave 4 perception updates:
- Fast path STOP on critical TTC
- Looming TTC computation
- ESTIMATED risk threshold margin scaling
"""

import pytest
from navigation.risk_estimator import RiskEstimator, RiskLevel
from navigation.temporal_navigator import TemporalNavigator, NavigationAction
from navigation.distance_navigator import DistanceNavigator
from vision.object_detector import DetectedObject, BoundingBox
from vision.motion_estimator import MotionEstimator


def test_fast_path_stop_on_critical_ttc():
    mock_dist_nav = DistanceNavigator()
    temp_nav = TemporalNavigator(mock_dist_nav)

    det = DetectedObject(
        label="person",
        confidence=0.95,
        bbox=BoundingBox(100, 100, 200, 300),
        distance=2.5,  # normally SLOW_DOWN or CONTINUE
        distance_provenance="MEASURED",
        fused_ttc_s=1.2,  # critical TTC <= 1.5s
    )

    decision = temp_nav.decide([det])
    assert decision.action == NavigationAction.STOP
    assert "Imminent collision" in decision.reason


def test_risk_estimator_scales_margins_for_estimated_provenance():
    re = RiskEstimator()

    # For MEASURED: CRITICAL_DISTANCE_M = 1.2 m.
    # At 1.5 m, MEASURED is not CRITICAL (evaluates as MEDIUM/HIGH)
    det_measured = DetectedObject(
        label="chair",
        confidence=0.9,
        bbox=BoundingBox(100, 100, 200, 200),
        distance=1.5,
        distance_provenance="MEASURED",
    )
    res_m = re.assess(det_measured)
    assert res_m.level in (RiskLevel.MEDIUM, RiskLevel.LOW)

    # For ESTIMATED uncalibrated: critical threshold is 1.2 * 1.40 + 0.20 = 1.88 m!
    # So 1.5 m must evaluate as CRITICAL!
    det_estimated = DetectedObject(
        label="chair",
        confidence=0.9,
        bbox=BoundingBox(100, 100, 200, 200),
        distance=1.5,
        distance_provenance="ESTIMATED",
    )
    res_e = re.assess(det_estimated)
    assert res_e.level == RiskLevel.CRITICAL
