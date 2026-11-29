"""
simulation/source.py

SyntheticSource: renders a Scenario into Frames with NumPy only (no
OpenCV, no DepthAI). Each frame carries:

  image     BGR corridor-like gradient with shaded object rectangles
  depth_mm  uint16 depth map: perspective floor gradient + walls + objects
            at their scenario distance (a SIMULATED depth map)
  truth     the objects present (label, bbox, confidence, distance)

Fully deterministic: no RNG, timestamps = start + index / fps.
"""

from typing import Dict, Optional, Tuple

import numpy as np

from camera.device import Frame, FrameSource, TruthObject
from simulation.scenarios import Scenario, ScenarioError

LABEL_COLORS_BGR: Dict[str, Tuple[int, int, int]] = {
    "person": (70, 70, 215),
    "chair": (60, 170, 225),
    "table": (70, 140, 90),
    "door": (150, 100, 60),
    "stairs": (200, 200, 60),
    "bottle": (200, 120, 200),
}
DEFAULT_COLOR_BGR = (160, 160, 160)

WALL_DEPTH_MM = 8000
CAMERA_FOCAL_X_HEIGHT = 700.0   # focal(px) * camera height(m) for the floor model
START_TIMESTAMP = 1000.0


def build_background(width: int, height: int) -> Tuple[np.ndarray, np.ndarray]:
    """Static corridor image + depth map (perspective floor, far walls)."""
    horizon = height // 2
    rows = np.arange(height, dtype=np.float32)

    # Image: ceiling lighter -> horizon -> floor darker, slight horizontal vignette.
    shade = np.where(rows < horizon,
                     150 - 40 * (rows / max(horizon, 1)),
                     100 - 50 * ((rows - horizon) / max(height - horizon, 1)))
    cols = np.abs(np.arange(width, dtype=np.float32) - width / 2) / (width / 2)
    img = (shade[:, None] * (1.0 - 0.15 * cols[None, :]))
    base = np.stack([img * 1.05, img, img * 0.95], axis=-1)
    base = np.clip(base, 0, 255).astype(np.uint8)

    # Depth: floor rows get closer toward the bottom; wall/ceiling stay far.
    depth = np.full((height, width), WALL_DEPTH_MM, dtype=np.uint16)
    floor_rows = np.arange(horizon + 1, height, dtype=np.float32)
    floor_mm = np.clip(CAMERA_FOCAL_X_HEIGHT / (floor_rows - horizon) * 1000.0,
                       600, WALL_DEPTH_MM).astype(np.uint16)
    depth[horizon + 1:, :] = floor_mm[:, None]
    return base, depth


def render_frame(scenario: Scenario, base: np.ndarray, base_depth: np.ndarray,
                 index: int):
    """Render scenario frame `index` -> (image, depth_mm, truth tuple)."""
    img = base.copy()
    depth = base_depth.copy()
    states = scenario.states_at(index)
    truth = []
    for st in sorted(states, key=lambda s: s.distance_m, reverse=True):  # far -> near
        x1, y1, x2, y2 = st.bbox
        color = np.array(LABEL_COLORS_BGR.get(st.label, DEFAULT_COLOR_BGR), np.float32)
        color = np.clip(color * (1.0 - 0.35 * min(st.distance_m / 6.0, 1.0)), 0, 255)
        img[y1:y2, x1:x2] = color.astype(np.uint8)
        edge = (color * 0.6).astype(np.uint8)
        img[y1:y2, x1:x1 + 2] = edge
        img[y1:y2, x2 - 2:x2] = edge
        img[y1:y1 + 2, x1:x2] = edge
        img[y2 - 2:y2, x1:x2] = edge
        depth[y1:y2, x1:x2] = np.uint16(round(st.distance_m * 1000.0))
        truth.append(TruthObject(st.label, st.bbox, st.confidence, st.distance_m))
    return img, depth, tuple(reversed(truth))  # report nearest-first


class SyntheticSource(FrameSource):
    """Deterministic scenario playback."""

    def __init__(self, scenario: Scenario, loop: bool = False,
                 start_timestamp: float = START_TIMESTAMP) -> None:
        self.scenario = scenario
        self._loop = loop
        self._t0 = start_timestamp
        self._base: Optional[np.ndarray] = None
        self._base_depth: Optional[np.ndarray] = None
        self._index = 0

    @property
    def name(self) -> str:
        return f"synthetic:{self.scenario.name}"

    @property
    def fps(self) -> Optional[float]:
        return self.scenario.fps

    def switch_to(self, scenario: Scenario) -> None:
        """Swap the playing scenario without letting the clock run backwards.

        The frame index consumed so far is folded into the start timestamp,
        so the next frame's timestamp continues from the last one. The
        MotionEstimator compares consecutive timestamps and must never see
        time reverse. Rendering reads ``_index % num_frames``, so the new
        scenario simply starts at its first frame.
        """
        if (scenario.width, scenario.height) != (self.scenario.width,
                                                 self.scenario.height):
            raise ScenarioError("cannot switch scenarios of different frame size")
        self._t0 += self._index / self.scenario.fps
        self.scenario = scenario
        self._index = 0

    def open(self) -> None:
        self._base, self._base_depth = build_background(
            self.scenario.width, self.scenario.height)
        self._index = 0

    def close(self) -> None:
        self._base = self._base_depth = None

    def read(self) -> Optional[Frame]:
        if self._base is None:
            return None
        n = self.scenario.num_frames
        if self._index >= n and not self._loop:
            return None
        img, depth, truth = render_frame(
            self.scenario, self._base, self._base_depth, self._index % n)
        frame = Frame(image=img, index=self._index,
                      timestamp=self._t0 + self._index / self.scenario.fps,
                      depth_mm=depth, truth=truth, source=self.name)
        self._index += 1
        return frame
