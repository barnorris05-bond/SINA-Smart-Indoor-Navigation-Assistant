"""
gui/theme.py

Colour palette and NumPy-only drawing helpers for the SINA HUD.

Deliberately imports NO OpenCV: every helper here works on uint8 BGR
arrays through NumPy, so the palette and blending logic are importable
and testable on a machine with no GUI stack. Functions that draw text
or boxes live in gui/panels.py, which receives the cv2 module from
gui/hud.py (imported lazily, inside render_hud).

Colour convention: BGR tuples, exactly like OpenCV and the rest of the
project (see vision/drawing.py).
"""

from typing import Dict, Optional, Tuple

Color = Tuple[int, int, int]

# ------------------------------------------------------------------
# Base UI
# ------------------------------------------------------------------
BACKGROUND: Color = (22, 22, 24)
PANEL: Color = (38, 40, 44)
PANEL_EDGE: Color = (66, 68, 72)
TEXT: Color = (236, 236, 236)
TEXT_DIM: Color = (150, 152, 156)
ACCENT: Color = (0, 200, 255)
GRID: Color = (74, 76, 80)

# ------------------------------------------------------------------
# Risk severity (display vocabulary asked for by the HUD spec)
# ------------------------------------------------------------------
SAFE: Color = (110, 200, 90)
CAUTION: Color = (60, 190, 240)
CRITICAL: Color = (70, 70, 240)

RISK_TIERS = ("SAFE", "CAUTION", "CRITICAL")

RISK_COLORS: Dict[str, Color] = {
    "SAFE": SAFE,
    "CAUTION": CAUTION,
    "CRITICAL": CRITICAL,
}

# RiskEstimator's classes (LOW/MEDIUM/HIGH/CRITICAL) mapped onto the
# three display severities. HIGH is still a caution: only the estimator
# calling something CRITICAL paints it red.
RISK_LEVEL_TO_TIER: Dict[str, str] = {
    "LOW": "SAFE",
    "MEDIUM": "CAUTION",
    "HIGH": "CAUTION",
    "CRITICAL": "CRITICAL",
}

# ------------------------------------------------------------------
# Navigation commands (exact NavigationAction member names)
# ------------------------------------------------------------------
ACTION_COLORS: Dict[str, Color] = {
    "CONTINUE": SAFE,
    "SLOW_DOWN": CAUTION,
    "MOVE_LEFT": (240, 190, 60),
    "MOVE_RIGHT": (240, 190, 60),
    "STOP": CRITICAL,
}

# ------------------------------------------------------------------
# Depth provenance badges: simulated readings are unmistakable
# ------------------------------------------------------------------
PROVENANCES = ("MEASURED", "SIMULATED", "UNAVAILABLE", "STALE")

PROVENANCE_COLORS: Dict[str, Color] = {
    "MEASURED": (170, 255, 170),
    "SIMULATED": (120, 200, 255),
    "UNAVAILABLE": (165, 165, 165),
    "STALE": (90, 140, 255),
}


# ------------------------------------------------------------------
# Lookups (total: never raise for unexpected input from a vendor model)
# ------------------------------------------------------------------
def risk_tier(risk_level: Optional[str]) -> str:
    """Map a RiskEstimator level onto SAFE / CAUTION / CRITICAL."""
    if risk_level is None:
        return "SAFE"
    return RISK_LEVEL_TO_TIER.get(str(risk_level).upper(), "SAFE")


def risk_color(tier: str) -> Color:
    return RISK_COLORS.get(str(tier).upper(), SAFE)


def action_color(action: str) -> Color:
    return ACTION_COLORS.get(str(action).upper(), TEXT)


def provenance_color(provenance: Optional[str]) -> Color:
    if provenance is None:
        return PROVENANCE_COLORS["UNAVAILABLE"]
    return PROVENANCE_COLORS.get(str(provenance).upper(),
                                 PROVENANCE_COLORS["UNAVAILABLE"])


def tier_color(risk_level: Optional[str]) -> Color:
    """Convenience: RiskEstimator level -> display colour in one step."""
    return risk_color(risk_tier(risk_level))


# ------------------------------------------------------------------
# NumPy-only compositing
# ------------------------------------------------------------------
def clamp_box(box: Tuple[int, int, int, int], width: int,
              height: int) -> Tuple[int, int, int, int]:
    """Order and clamp (x1, y1, x2, y2) to the frame; may return an empty box."""
    x1, y1, x2, y2 = box
    if x2 < x1:
        x1, x2 = x2, x1
    if y2 < y1:
        y1, y2 = y2, y1
    x1 = max(0, min(int(x1), width))
    x2 = max(0, min(int(x2), width))
    y1 = max(0, min(int(y1), height))
    y2 = max(0, min(int(y2), height))
    return x1, y1, x2, y2


def blend(img, box: Tuple[int, int, int, int], color: Color,
          alpha: float = 0.6):
    """
    Alpha-blend `color` over a box of a uint8 BGR image, in place.

    Returns the image for chaining. Out-of-frame boxes are clamped and
    degenerate boxes are a no-op, so callers never need to pre-check.
    """
    import numpy as np

    height, width = img.shape[:2]
    x1, y1, x2, y2 = clamp_box(box, width, height)
    if x2 <= x1 or y2 <= y1:
        return img
    alpha = float(min(max(alpha, 0.0), 1.0))
    region = img[y1:y2, x1:x2].astype(np.float32)
    tint = np.array(color, dtype=np.float32)
    img[y1:y2, x1:x2] = (region * (1.0 - alpha) + tint * alpha).astype(np.uint8)
    return img


def fill(img, box: Tuple[int, int, int, int], color: Color):
    """Paint a box with an opaque colour (no blending)."""
    import numpy as np

    height, width = img.shape[:2]
    x1, y1, x2, y2 = clamp_box(box, width, height)
    if x2 <= x1 or y2 <= y1:
        return img
    img[y1:y2, x1:x2] = np.array(color, dtype=np.uint8)
    return img
