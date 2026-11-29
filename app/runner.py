"""
app/runner.py

Frame loop + run statistics + console reporting. Source-agnostic: it
only calls FrameSource.read() and SinaPipeline.process().
"""

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Optional

from app.display import Display
from app.pipeline import FrameResult, SinaPipeline
from camera.device import FrameSource


@dataclass
class RunStats:
    frames: int = 0
    detections: int = 0
    announcements: int = 0
    elapsed_s: float = 0.0
    actions: Counter = field(default_factory=Counter)
    provenance: Counter = field(default_factory=Counter)

    def add(self, result: FrameResult) -> None:
        self.frames += 1
        self.detections += len(result.detections)
        self.announcements += len(result.announcements)
        self.actions[result.decision.action.name] += 1
        for d in result.detections:
            self.provenance[d.distance_provenance] += 1

    def format(self) -> str:
        fps = self.frames / self.elapsed_s if self.elapsed_s > 0 else 0.0
        acts = ", ".join(f"{k}={v}" for k, v in sorted(self.actions.items())) or "-"
        prov = ", ".join(f"{k}={v}" for k, v in sorted(self.provenance.items())) or "-"
        return (f"Run summary: {self.frames} frames in {self.elapsed_s:.2f}s "
                f"({fps:.1f} fps) | detections={self.detections} | "
                f"announcements={self.announcements}\n"
                f"  decisions: {acts}\n  distance provenance: {prov}")


class ChangeReporter:
    """Prints one line whenever the navigation action changes (headless mode)."""

    def __init__(self, printer: Callable[[str], None] = print) -> None:
        self._print = printer
        self._last: Optional[str] = None

    def __call__(self, result: FrameResult) -> None:
        action = result.decision.action.name
        if action != self._last:
            self._last = action
            self._print(f"[frame {result.index:04d} t={result.timestamp:.2f}] "
                        f"{action}: {result.decision.reason}")


def run_loop(
    source: FrameSource,
    pipeline: SinaPipeline,
    display: Optional[Display] = None,
    max_frames: Optional[int] = None,
    reporter: Optional[Callable[[FrameResult], None]] = None,
    pace: bool = False,
) -> RunStats:
    stats = RunStats()
    started = time.perf_counter()
    wait_ms = 1
    if pace and source.fps:
        wait_ms = max(1, int(1000.0 / source.fps))
    try:
        while max_frames is None or stats.frames < max_frames:
            frame = source.read()
            if frame is None:
                break
            result = pipeline.process(frame)
            stats.add(result)
            if reporter is not None:
                reporter(result)
            if display is not None and not display.show(frame, result, wait_ms):
                break
    finally:
        stats.elapsed_s = time.perf_counter() - started
    return stats
