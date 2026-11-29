"""
gui/

SINA's visual debug dashboard.

Public API (all NumPy-only imports; OpenCV is loaded lazily inside
render_hud, so importing this package never pulls in cv2):

    HudState, HudObject, HudAlert, HudContext   state model
    render_hud(frame, state)                    pure renderer
    theme, panels                               layout primitives

The renderer is a pure function of (frame, state): no window, no clock,
no pipeline access - see tests/test_gui_hud.py.
"""

from gui.hud import (ALERT_FEED_SIZE, BANNER_HEIGHT, HudAlert, HudContext,
                     HudObject, HudState, render_hud)

__all__ = [
    "ALERT_FEED_SIZE",
    "BANNER_HEIGHT",
    "HudAlert",
    "HudContext",
    "HudObject",
    "HudState",
    "render_hud",
]
