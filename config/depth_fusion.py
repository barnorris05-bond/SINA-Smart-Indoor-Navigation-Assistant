"""
config/depth_fusion.py

Object-distance fusion configuration (Phases B-D).

Small by design: fusion has exactly two tunables. The distance VALUES
used in mock mode live in config/mock_depth.py; navigation thresholds
live in config/navigation.py.

!!! Development/test values — recalibrate with real stereo (Phase E/F) !!!
"""

# A measurement older than this (seconds, per DepthMeasurement.timestamp)
# is treated as STALE by the fusion layer even if the provider forgot to
# mark it — defense in depth so old values never silently drive decisions.
# Real stereo runs at ~15 FPS, so anything >2s old is unusably old.
MEASUREMENT_STALE_S = 2.0

# DEVELOPMENT/TEST ONLY: allow SIMULATED distances to flow into
# navigation decisions. Must be False once real depth is validated,
# or mock values could contaminate a live assistive system.
ALLOW_SIMULATED_FOR_NAVIGATION = True

from pathlib import Path

# HuggingFace model checkpoint for indoor monocular metric depth
MONOCULAR_MODEL_ID = "depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf"

# Calibration scale file path
MONOCULAR_SCALE_PATH = Path(__file__).resolve().parent.parent / "calibration" / "monocular_scale.json"

# Inner-core ROI ratios for foreground MAD fusion:
# 50% width centered, 60% height centered
ROI_WIDTH_RATIO = 0.50
ROI_HEIGHT_RATIO = 0.60

# Percentile anchor for closest robust depth
PERCENTILE_ANCHOR = 35.0
