"""
app/recording.py

Session recording for `--record PATH.jsonl` (Sprint C).

One live / video / synthetic run produces two files:

    PATH.jsonl          MeasurementRecord per (frame, object)
    PATH.events.jsonl   EventLogger frame trace (decision + annotations)

They are deliberately separate files. `evaluation.analysis` parses a
measurements file strictly - a single non-record line rejects the whole
dataset - so mixing event lines into it would make `python -m
evaluation analyze PATH.jsonl` fail by construction.

Provenance is never invented here: records carry the distance and
provenance exactly as DistanceFusion stamped them, and ground truth is
left None (SIMULATED distances are not measurements).
"""

from pathlib import Path
from typing import List, Optional

from evaluation.event_log import EventLogger
from evaluation.recorder import MeasurementRecorder
from evaluation.record import MeasurementRecord
from navigation.navigator import NavigationDecision
from vision.object_detector import DetectedObject

EVENTS_SUFFIX = ".events.jsonl"


def events_path_for(records_path) -> Path:
    """`runs/a.jsonl` -> `runs/a.events.jsonl`."""
    path = Path(records_path)
    if path.name.endswith(EVENTS_SUFFIX):
        return path
    return path.with_suffix(".events.jsonl")


class SessionRecorder:
    """
    Feeds one run into MeasurementRecorder + EventLogger.

    Duck-types the pipeline's recorder hook: `capture(frame_id,
    timestamp, detections, decision)` is called once per frame, and
    `close()` once at shutdown.
    """

    def __init__(self, records_path, scene_id: str,
                 event_sink=None) -> None:
        self.records_path = Path(records_path)
        self.events_path = events_path_for(self.records_path) if event_sink is None \
            else Path(event_sink)
        self.records_path.parent.mkdir(parents=True, exist_ok=True)
        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        self.scene_id = scene_id
        # Create the measurements file up front: a run that detects nothing
        # still leaves a well-formed (empty) dataset rather than a missing
        # path that downstream tooling cannot distinguish from a typo.
        self.records_path.touch(exist_ok=True)
        self._recorder = MeasurementRecorder(scene_id, event_sink=self.events_path)
        self.frames = 0
        self.records_written = 0

    # ------------------------------------------------------
    # Pipeline hook
    # ------------------------------------------------------

    def capture(
        self,
        frame_id: int,
        timestamp: float,
        detections: List[DetectedObject],
        decision: NavigationDecision,
    ) -> List[MeasurementRecord]:
        """Record one frame: event line first, then its measurement records."""
        rows = self._recorder.capture_frame(
            frame_id, timestamp, detections, decision)
        self.frames += 1
        if rows:
            with self.records_path.open("a", encoding="utf-8") as handle:
                for row in rows:
                    handle.write(row.to_json() + "\n")
            self.records_written += len(rows)
        return rows

    def close(self) -> None:
        self._recorder.close()

    # ------------------------------------------------------
    # Introspection (reporting / tests)
    # ------------------------------------------------------

    @property
    def records(self) -> List[MeasurementRecord]:
        return self._recorder.records

    def summary(self) -> str:
        return ("Recorded {0} frames | {1} measurement records -> {2} "
                "| events -> {3}").format(
                    self.frames, self.records_written,
                    self.records_path, self.events_path)


def open_session(records_path, scene_id: str,
                 event_sink: Optional[str] = None) -> SessionRecorder:
    """Small factory used by app/cli.py."""
    return SessionRecorder(records_path, scene_id, event_sink=event_sink)


__all__ = ["EVENTS_SUFFIX", "SessionRecorder", "events_path_for", "open_session"]
_ = EventLogger  # re-exported for callers that only need the type
