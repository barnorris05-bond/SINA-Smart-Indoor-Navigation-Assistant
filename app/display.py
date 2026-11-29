"""
app/display.py

Display backends for the run loop.

    NullDisplay        no output (headless)
    OpenCvDisplay       live window rendering the gui/ HUD, q / Esc quits
    ImageExportDisplay  headless HUD rendering written to PNG files

The heavy lifting is gui/hud.render_hud(), which is a pure function of
(frame, HudState). This module only resolves a FrameResult into that
HudState and owns the window / file side effects.

OpenCV is imported lazily, inside the backends that need it: a headless
run (the offline default) must never import cv2 - tests/test_cli.py
enforces exactly that.
"""

import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from app.pipeline import FrameResult
from camera.device import Frame
from gui.hud import (HudAlert, HudContext, HudObject, HudState, render_hud)

# Hold counters that TemporalNavigator embeds in its reason strings,
# e.g. "holding SLOW_DOWN pending de-escalation confirmation (2/3)".
_HOLD = re.compile(r"\((\d+)\s*/\s*(\d+)\)")


class Display(ABC):
    @abstractmethod
    def show(self, frame: Frame, result: FrameResult, wait_ms: int = 1) -> bool:
        """Render one frame. Return False when the user asked to quit."""

    def configure(self, context: HudContext) -> None:
        """Attach run-level context (provider, source, audio). Optional."""
        return None

    def close(self) -> None:
        return None


class NullDisplay(Display):
    def show(self, frame, result, wait_ms=1) -> bool:
        return True


# ==========================================================
# HUD state resolution (shared by window + export backends)
# ==========================================================

def hud_state_from_result(
    frame: Frame,
    result: FrameResult,
    context: Optional[HudContext] = None,
    fps: Optional[float] = None,
) -> HudState:
    """
    Resolve one FrameResult into a display-ready HudState.

    Pure: reads the result, never mutates it, performs no I/O.
    """
    context = context or HudContext()
    objects = [_hud_object(det) for det in result.detections]

    match = _HOLD.search(result.decision.reason or "")
    persistence = (match.group(1) + "/" + match.group(2)) if match else None

    coverage = _depth_coverage(context)
    return HudState(
        command=result.decision.action.name,
        reason=result.decision.reason or "",
        priority=result.decision.priority,
        persistence=persistence,
        provider=context.provider_name,
        source=context.source_name or frame.source,
        frame_index=frame.index,
        timestamp=frame.timestamp,
        fps=fps,
        depth_coverage=coverage,
        depth_state=_depth_state(objects, coverage),
        objects=objects,
        alerts=_alerts(context),
        width=frame.shape[1],
        height=frame.shape[0],
    )


def _hud_object(det) -> HudObject:
    return HudObject(
        label=det.label,
        bbox=(det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2),
        risk_level=det.risk_level,
        distance_m=det.distance,
        provenance=det.distance_provenance or "UNAVAILABLE",
        closing_mps=det.closing_rate_mps,
        track_id=det.track_id,
    )


def _depth_coverage(context: HudContext) -> Optional[float]:
    """Valid-pixel ratio of the provider's latest depth frame, if it has one."""
    provider = context.provider
    if provider is None or not hasattr(provider, "get_frame"):
        return None
    try:
        depth = provider.get_frame()
    except Exception:                      # a provider must never break the HUD
        return None
    if depth is None:
        return None
    from depth.validity import validate_depth_frame

    try:
        return float(validate_depth_frame(depth)["valid_ratio"])
    except Exception:
        return None


def _depth_state(objects, coverage: Optional[float]) -> str:
    """MEASURED / SIMULATED / UNAVAILABLE / STALE for the frame header."""
    if coverage is not None and coverage <= 0.0:
        return "UNAVAILABLE"
    provenance = {obj.provenance for obj in objects}
    for candidate in ("MEASURED", "SIMULATED", "STALE"):
        if candidate in provenance:
            return candidate
    return "UNAVAILABLE"


def _alerts(context: HudContext) -> list:
    audio = context.audio
    recent = getattr(audio, "recent", None)
    if not recent:
        return []
    return [HudAlert(action=item.action, text=item.text) for item in recent]


# ==========================================================
# Window backend
# ==========================================================

class OpenCvDisplay(Display):
    WINDOW = "SINA"

    def __init__(self) -> None:
        try:
            import cv2
        except ImportError as error:
            raise RuntimeError(
                "OpenCV is required for the live window "
                "(pip install opencv-python) - or pass --headless."
            ) from error
        self._cv2 = cv2
        self._context = HudContext()
        from utils.fps import FPS
        self._fps = FPS()

    def configure(self, context: HudContext) -> None:
        self._context = context

    def show(self, frame: Frame, result: FrameResult, wait_ms: int = 1) -> bool:
        cv2 = self._cv2
        state = hud_state_from_result(frame, result, self._context,
                                      fps=self._fps.update())
        cv2.imshow(self.WINDOW, render_hud(frame.image, state))
        key = cv2.waitKey(max(1, int(wait_ms))) & 0xFF
        return key not in (ord("q"), 27)

    def close(self) -> None:
        self._cv2.destroyAllWindows()


# ==========================================================
# Headless export backend
# ==========================================================

class ImageExportDisplay(Display):
    """
    Write the HUD-rendered frame to `<directory>/frame_000000.png`.

    Used by `--headless --export-dir DIR`: it exercises exactly the same
    renderer as the window without needing a GUI stack.
    """

    def __init__(self, directory, every_n: int = 1, prefix: str = "frame") -> None:
        try:
            import cv2
        except ImportError as error:
            raise RuntimeError(
                "OpenCV is required to export frames "
                "(pip install opencv-python) - or drop --export-dir."
            ) from error
        if every_n < 1:
            raise ValueError("every_n must be >= 1")
        self._cv2 = cv2
        self._dir = Path(directory)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._every = int(every_n)
        self._prefix = prefix
        self._context = HudContext()
        self.written = 0

    def configure(self, context: HudContext) -> None:
        self._context = context

    def show(self, frame: Frame, result: FrameResult, wait_ms: int = 1) -> bool:
        if frame.index % self._every != 0:
            return True
        state = hud_state_from_result(frame, result, self._context)
        path = self._dir / (self._prefix + "_" + format(frame.index, "06d") + ".png")
        self._cv2.imwrite(str(path), render_hud(frame.image, state))
        self.written += 1
        return True
