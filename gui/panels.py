"""
gui/panels.py

Individual HUD panels. Each function draws onto an existing uint8 BGR
array (in place, returning it) and receives the cv2 module from
gui/hud.py, so this module itself never imports OpenCV.

All geometry is clamped to the frame, and panels degrade gracefully on
small frames (down to ~240x180) instead of raising: the HUD must never
be able to crash a navigation run.
"""

from typing import List, Optional

from gui import theme
from gui.hud import BANNER_HEIGHT, HudAlert, HudObject, HudState

LANE_LABELS = ("LEFT", "CENTER", "RIGHT")


# ------------------------------------------------------------------
# text helpers
# ------------------------------------------------------------------
def _text(img, text: str, xy, color, cv2, scale: float = 0.45,
          thickness: int = 1) -> None:
    if not text:
        return
    cv2.putText(img, text, xy, cv2.FONT_HERSHEY_SIMPLEX, scale, color,
                thickness, cv2.LINE_AA)


def _text_width(text: str, cv2, scale: float = 0.45,
                thickness: int = 1) -> int:
    if not text:
        return 0
    (width, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX,
                                    scale, thickness)
    return width


def _truncate(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _banner_height(state: HudState) -> int:
    """Banner shrinks (or disappears) on very short frames."""
    if state.height < 80:
        return max(18, state.height // 5)
    return min(BANNER_HEIGHT, max(28, state.height // 4))


def _fits(state: HudState, min_width: int, min_height: int) -> bool:
    return state.width >= min_width and state.height >= min_height


def _scene_top(state: HudState) -> int:
    """
    First frame row the banner does not own.

    The banner is drawn first and stays on top, so scene overlays are
    kept below this line: a box or label plate that drifted into the
    top strip would otherwise have its text painted over.
    """
    return _banner_height(state) + 3


# ------------------------------------------------------------------
# 1. navigation region lanes
# ------------------------------------------------------------------
def draw_lanes(img, state: HudState, cv2) -> None:
    """Subtle dashed dividers + labels for the three corridors."""
    height, width = img.shape[:2]
    if width < 30 or height < 12:
        return

    third = width // 3
    banner = _banner_height(state)
    top = min(height - 1, banner + 4)

    for x in (third, 2 * third):
        if 0 < x < width:
            y = top
            while y < height:
                cv2.line(img, (x, y), (x, min(y + 11, height - 1)),
                         theme.GRID, 1)
                y += 22

    if _fits(state, 180, 60):
        label_y = min(height - 4, banner + 18)
        for label, x0 in zip(LANE_LABELS, (6, third + 6, 2 * third + 6)):
            if x0 < width - 10:
                _text(img, label, (x0, label_y), theme.GRID, cv2, 0.4)


# ------------------------------------------------------------------
# 2. tracked obstacle overlays
# ------------------------------------------------------------------
def _object_lines(obj: HudObject) -> List[str]:
    head = obj.label
    if obj.track_id is not None:
        head = "#" + str(obj.track_id) + " " + head

    if obj.distance_m is None:
        distance = "distance n/a"
    else:
        distance = format(obj.distance_m, ".2f") + " m"

    if obj.closing_mps is not None:
        distance += "  " + format(obj.closing_mps, "+.2f") + " m/s"

    return [head, distance]


def draw_objects(img, state: HudState, cv2) -> None:
    """Risk-coloured boxes with id, distance, closing rate, provenance."""
    height, width = img.shape[:2]
    top = _scene_top(state)
    for obj in state.objects:
        x1, y1, x2, y2 = theme.clamp_box(obj.bbox, width, height)
        if x2 <= x1 or y2 <= y1:
            continue

        # Crop to the visible scene instead of drawing under the banner:
        # an obstacle reaching into the top strip still gets a marker.
        y1 = max(y1, top)
        if y2 <= y1:
            y2 = min(height, y1 + 2)

        color = theme.risk_color(obj.tier)
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)

        lines = _object_lines(obj)
        badge = str(obj.provenance).upper()
        badge_color = theme.provenance_color(badge)

        if not _fits(state, 200, 90):
            continue

        scale = 0.42
        line_h = 14
        pad = 4
        widest = max([_text_width(line, cv2, scale) for line in lines]
                     + [_text_width(badge, cv2, 0.38)])
        plate_w = min(width - 2, widest + 2 * pad)
        plate_h = line_h * len(lines) + 20

        px1 = max(0, min(x1, width - plate_w))
        py1 = y1 - plate_h - 3
        if py1 < top:                    # no room above: draw inside
            py1 = max(y1 + 3, top)
        # Keep the plate on the frame and out of the banner strip.
        py1 = max(top, min(py1, height - plate_h - 1))
        theme.blend(img, (px1, py1, px1 + plate_w, py1 + plate_h),
                    theme.BACKGROUND, 0.78)

        ty = py1 + 13
        for line in lines:
            _text(img, _truncate(line, 34), (px1 + pad, ty), color, cv2, scale)
            ty += line_h

        # Provenance badge: SIMULATED is never mistaken for a measurement.
        _text(img, badge, (px1 + pad, ty), badge_color, cv2, 0.38)


# ------------------------------------------------------------------
# 3. navigation decision banner
# ------------------------------------------------------------------
def draw_banner(img, state: HudState, cv2) -> None:
    """High-contrast command banner across the top of the frame."""
    height, width = img.shape[:2]
    banner_h = _banner_height(state)
    color = theme.action_color(state.command)

    # 0.90: a bright scene behind the strip must not tint the command
    # text, and the bar has to stay uniform across the whole width.
    theme.blend(img, (0, 0, width, banner_h), theme.BACKGROUND, 0.90)
    theme.fill(img, (0, banner_h - 3, width, banner_h), color)

    if banner_h < 24 or width < 120:
        return

    big = 0.62 if banner_h >= 52 else 0.46
    _text(img, state.command, (8, banner_h - 10), color, cv2, big, 2)

    right = width - 8
    if state.persistence:
        chip = "hold " + state.persistence
        chip_w = _text_width(chip, cv2, 0.4) + 12
        chip_x = max(8, right - chip_w)
        theme.blend(img, (chip_x, 4, chip_x + chip_w, 4 + 18),
                    theme.PANEL, 0.85)
        _text(img, chip, (chip_x + 6, 18), theme.TEXT_DIM, cv2, 0.4)

    if banner_h >= 46:
        command_w = _text_width(state.command, cv2, big, 2)
        reason_x = min(width - 6, 12 + command_w)
        room = max(0, (width - reason_x) // 7)
        if room >= 8:
            _text(img, _truncate(state.reason, room),
                  (reason_x, banner_h - 12), theme.TEXT, cv2, 0.4)


# ------------------------------------------------------------------
# 4. telemetry / depth health panel
# ------------------------------------------------------------------
def _coverage_text(coverage: Optional[float]) -> str:
    if coverage is None:
        return "n/a"
    return str(int(round(coverage * 100.0))) + "%"


def draw_telemetry(img, state: HudState, cv2) -> None:
    """Corner readout: provider, depth health, fps, source, frame."""
    height, width = img.shape[:2]
    if not _fits(state, 260, 130):
        return

    lines = [
        "provider  " + str(state.provider),
        "depth     " + _coverage_text(state.depth_coverage)
        + " " + str(state.depth_state),
        "fps       " + ("-" if state.fps is None else format(state.fps, ".1f")),
        "source    " + _truncate(state.source, 20),
        "frame     " + str(state.frame_index),
    ]

    scale = 0.38
    line_h = 13
    pad = 6
    panel_w = max(_text_width(line, cv2, scale) for line in lines) + 2 * pad
    panel_h = line_h * len(lines) + 2 * pad
    x2 = width - 6
    y2 = min(height - 6, _banner_height(state) + panel_h + 6)
    x1 = max(6, x2 - panel_w)
    y1 = max(0, y2 - panel_h)

    theme.blend(img, (x1, y1, x2, y2), theme.BACKGROUND, 0.88)
    cv2.rectangle(img, (x1, y1), (x2, y2), theme.PANEL_EDGE, 1)

    ty = y1 + pad + 9
    for index, line in enumerate(lines):
        color = theme.ACCENT if index == 0 else theme.TEXT_DIM
        _text(img, line, (x1 + pad, ty), color, cv2, scale)
        ty += line_h


# ------------------------------------------------------------------
# 5. scrolling audio / alert feed
# ------------------------------------------------------------------
def draw_alerts(img, state: HudState, cv2) -> None:
    """Bottom-left feed of recent spoken / console-logged announcements."""
    height, width = img.shape[:2]
    alerts: List[HudAlert] = state.ordered_alerts()
    if not alerts or not _fits(state, 240, 120):
        return

    scale = 0.38
    line_h = 13
    pad = 6
    room = max(18, (width - 60) // 6)
    rendered = [
        _truncate(alert.text, room) for alert in alerts
    ]
    panel_w = min(width - 12,
                  max(_text_width(line, cv2, scale) for line in rendered)
                  + 2 * pad)
    panel_h = line_h * len(rendered) + 2 * pad + 4

    x1 = 6
    y2 = height - 6
    y1 = max(0, y2 - panel_h)
    x2 = min(width - 6, x1 + panel_w)

    theme.blend(img, (x1, y1, x2, y2), theme.BACKGROUND, 0.88)
    cv2.rectangle(img, (x1, y1), (x2, y2), theme.PANEL_EDGE, 1)

    ty = y1 + pad + 9
    for alert, line in zip(alerts, rendered):
        _text(img, line, (x1 + pad, ty),
              theme.action_color(alert.action), cv2, scale)
        ty += line_h
