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
    inference_ms_total: float = 0.0
    processing_ms_total: float = 0.0
    timing_samples: int = 0
    dropped_frames: int = 0
    actions: Counter = field(default_factory=Counter)
    provenance: Counter = field(default_factory=Counter)

    def add(self, result: FrameResult) -> None:
        self.frames += 1
        self.detections += len(result.detections)
        self.announcements += len(result.announcements)
        if result.inference_ms is not None and result.processing_ms is not None:
            self.inference_ms_total += result.inference_ms
            self.processing_ms_total += result.processing_ms
            self.timing_samples += 1
        self.actions[result.decision.action.name] += 1
        for d in result.detections:
            self.provenance[d.distance_provenance] += 1

    def format(self) -> str:
        fps = self.frames / self.elapsed_s if self.elapsed_s > 0 else 0.0
        latency = (
            f"inference avg={self.inference_ms_total / self.timing_samples:.1f} ms, "
            f"pipeline avg={self.processing_ms_total / self.timing_samples:.1f} ms"
            if self.timing_samples else "inference/pipeline latency=n/a"
        )
        acts = ", ".join(f"{k}={v}" for k, v in sorted(self.actions.items())) or "-"
        prov = ", ".join(f"{k}={v}" for k, v in sorted(self.provenance.items())) or "-"
        return (f"Run summary: {self.frames} frames in {self.elapsed_s:.2f}s "
                f"({fps:.1f} fps) | detections={self.detections} | "
                f"announcements={self.announcements}\n"
                f"  latency: {latency} | dropped frames={self.dropped_frames}\n"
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
                if source.is_live:
                    time.sleep(0.02)
                    continue
                break
            result = pipeline.process(frame)
            stats.add(result)
            if reporter is not None:
                reporter(result)
            if display is not None and not display.show(frame, result, wait_ms):
                break
    finally:
        stats.elapsed_s = time.perf_counter() - started
        stats.dropped_frames = int(getattr(source, "dropped_frames", 0) or 0)
    return stats
