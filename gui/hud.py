"""
gui/hud.py

The SINA heads-up display.

`render_hud(frame, state)` is a PURE function: it takes a uint8 BGR
frame plus a fully-resolved HudState and returns a NEW annotated image.
It never mutates its input, never opens a window, never reads the
clock and never touches the pipeline - which is exactly why the HUD is
unit-testable headlessly (see tests/test_gui_hud.py).

OpenCV is imported lazily inside render_hud, so importing this module
(and everything that imports it, e.g. app/display.py) stays free of
cv2. tests/test_cli.py enforces that: a headless run must not import
cv2, and it does not.

Layout
    banner       top strip: stabilized command + reason + persistence
    lanes        LEFT / CENTER / RIGHT corridor guides
    objects      risk-coloured boxes with id, distance, closing rate
                 and an explicit depth-provenance badge
    telemetry    provider, depth coverage/state, fps, source, frame
    alerts       last few spoken / logged announcements
"""

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from gui import theme

#: Height of the command banner in pixels (shrinks on tiny frames).
BANNER_HEIGHT = 76

#: How many announcements the on-screen feed keeps.
ALERT_FEED_SIZE = 5


@dataclass(frozen=True)
class HudObject:
    """One tracked obstacle, already reduced to display-ready values."""

    label: str
    bbox: Tuple[int, int, int, int]
    risk_level: Optional[str] = None
    distance_m: Optional[float] = None
    provenance: str = "UNAVAILABLE"
    closing_mps: Optional[float] = None
    track_id: Optional[int] = None

    @property
    def tier(self) -> str:
        return theme.risk_tier(self.risk_level)


@dataclass(frozen=True)
class HudAlert:
    """One announcement shown in the scrolling feed."""

    action: str
    text: str


@dataclass
class HudContext:
    """
    Run-level facts a single frame cannot carry.

    Populated once by app/cli.py; all fields are optional so the HUD can
    be rendered from a bare HudState in tests.
    """

    provider_name: str = "mock"
    source_name: str = ""
    nominal_fps: Optional[float] = None
    provider: object = None          # DepthProvider, for depth health
    audio: object = None             # AudioManager, for the alert feed


@dataclass
class HudState:
    """Everything the HUD draws, resolved into plain values."""

    command: str = "CONTINUE"
    reason: str = ""
    priority: int = 0
    persistence: Optional[str] = None

    provider: str = "mock"
    source: str = ""
    frame_index: int = 0
    timestamp: float = 0.0
    fps: Optional[float] = None
    depth_coverage: Optional[float] = None
    depth_state: str = "UNAVAILABLE"

    objects: List[HudObject] = field(default_factory=list)
    alerts: List[HudAlert] = field(default_factory=list)

    width: int = 0
    height: int = 0

    def ordered_alerts(self, limit: int = ALERT_FEED_SIZE) -> List[HudAlert]:
        """Most recent last (reading order for the on-screen feed)."""
        return list(self.alerts)[-limit:]


def render_hud(frame, state: HudState, context: Optional[HudContext] = None):
    """
    Render `state` onto a copy of `frame` and return the new image.

    Parameters
    ----------
    frame : numpy.ndarray
        uint8 BGR image, shape (H, W, 3).
    state : HudState
        Values to draw. Only read, never mutated.
    context : HudContext, optional
        Unused by the drawing itself (the state is already resolved); it
        is accepted so callers can pass the run context through one
        signature as the HUD grows.

    Returns
    -------
    numpy.ndarray
        A new uint8 BGR image of the same shape and dtype.
    """
    import cv2  # lazy: a headless run must never import OpenCV
    import numpy as np

    # Deferred on purpose: gui.panels imports the HudState model defined
    # above, so importing it at module scope would be circular.
    from gui import panels

    if frame is None:
        raise ValueError("render_hud: frame is None")
    image = np.asarray(frame)
    if image.dtype != np.uint8:
        raise ValueError(
            "render_hud: expected a uint8 BGR frame, got " + str(image.dtype)
        )
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError(
            "render_hud: expected (H, W, 3) BGR, got " + str(image.shape)
        )

    # Non-destructive: every pixel change happens on this copy.
    out = image.copy()
    state.width, state.height = out.shape[1], out.shape[0]

    # Banner first: it owns the top strip, and the scene overlays are
    # clamped below it so label plates are never painted over.
    panels.draw_banner(out, state, cv2)
    panels.draw_lanes(out, state, cv2)
    panels.draw_objects(out, state, cv2)
    panels.draw_telemetry(out, state, cv2)
    panels.draw_alerts(out, state, cv2)
    return out


__all__ = [
    "ALERT_FEED_SIZE",
    "BANNER_HEIGHT",
    "HudAlert",
    "HudContext",
    "HudObject",
    "HudState",
    "render_hud",
    "theme",
]

# `Sequence` is re-exported for type-checkers of callers building states.
_ = Sequence
