"""
evaluation/replay_cli.py

`python -m evaluation replay` (Sprint C).

Two sources, one trace format:

    --input PATH.events.jsonl   a recorded session (written by --record)
    --scenario NAME             a built-in synthetic scenario, re-run NOW

Both produce identical entries - (frame, timestamp, action, reason,
object count) - so a recording can be compared against a fresh run of
the same scenario. Given BOTH, this command asserts determinism: the
recorded trace and the replayed scenario must agree frame by frame on
frame id, action and reason.

Determinism comes from the pipeline itself: SyntheticSource is a
function of the frame index, FrameClock advances only from frame
timestamps, and the decision layers keep all state in the instance
created for this run. No wall clock, no RNG, no hardware.
"""

import sys
from typing import List, Optional

from evaluation.analysis import DatasetError
from evaluation.reporting import load_jsonl_events
from simulation.scenarios import ScenarioError, get_scenario, scenario_names


def _entry(frame_id, timestamp, action, reason, objects) -> dict:
    return {
        "frame": int(frame_id),
        "ts": float(timestamp),
        "action": str(action),
        "reason": str(reason or ""),
        "objects": int(objects),
    }


# ------------------------------------------------------------------
# Sources
# ------------------------------------------------------------------
def scenario_trace(name: str, max_frames: Optional[int] = None) -> List[dict]:
    """Run a built-in scenario through the REAL pipeline, deterministically."""
    from app.pipeline import FrameClock, SinaPipeline
    from audio.audio_manager import build_audio_manager
    from depth.provider_factory import build_provider
    from simulation.source import SyntheticSource
    from simulation.stubs import TruthDetector

    scenario = get_scenario(name)
    source = SyntheticSource(scenario)
    clock = FrameClock()
    provider = build_provider("mock", mock_mode="depthmap", clock=clock)
    audio = build_audio_manager("off", clock=clock)
    pipeline = SinaPipeline(TruthDetector(), provider, audio, clock=clock)

    entries: List[dict] = []
    source.open()
    pipeline.start()
    try:
        while max_frames is None or len(entries) < max_frames:
            frame = source.read()
            if frame is None:
                break
            result = pipeline.process(frame)
            entries.append(_entry(result.index, result.timestamp,
                                  result.decision.action.name,
                                  result.decision.reason,
                                  len(result.detections)))
    finally:
        pipeline.stop()
        source.close()
    return entries


def recorded_trace(path, max_frames: Optional[int] = None) -> List[dict]:
    """Read an EventLogger JSONL trace (the --record events file)."""
    entries: List[dict] = []
    for event in load_jsonl_events(path):
        if event.get("type") != "frame":
            continue
        entries.append(_entry(event.get("frame", len(entries)),
                              event.get("ts", 0.0),
                              event.get("action", "?"),
                              event.get("action_reason", ""),
                              len(event.get("objects") or [])))
        if max_frames is not None and len(entries) >= max_frames:
            break
    return entries


# ------------------------------------------------------------------
# Trace formatting / comparison
# ------------------------------------------------------------------
def action_changes(entries: List[dict]) -> List[dict]:
    """Entries where the displayed action changed (the auditable sparse trace)."""
    changes, previous = [], None
    for entry in entries:
        if entry["action"] != previous:
            changes.append(entry)
            previous = entry["action"]
    return changes


def format_change(entry: dict) -> str:
    return "[frame {0:04d} t={1:.2f}] {2}: {3}".format(
        entry["frame"], entry["ts"], entry["action"], entry["reason"])


def action_counts(entries: List[dict]) -> str:
    counts = {}
    for entry in entries:
        counts[entry["action"]] = counts.get(entry["action"], 0) + 1
    return ", ".join("{0}={1}".format(k, v) for k, v in sorted(counts.items()))


def first_difference(recorded: List[dict], replayed: List[dict]) -> Optional[int]:
    """
    Index of the first disagreement, or None when the traces match.

    An index equal to min(len(a), len(b)) means one trace is a strict
    prefix of the other (a length mismatch, not a value mismatch).
    """
    for index in range(min(len(recorded), len(replayed))):
        left, right = recorded[index], replayed[index]
        if (left["frame"], left["action"], left["reason"]) != \
                (right["frame"], right["action"], right["reason"]):
            return index
    if len(recorded) != len(replayed):
        return min(len(recorded), len(replayed))
    return None


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------
def main_replay(args) -> int:
    """Entry point for `python -m evaluation replay ...`."""
    input_path = getattr(args, "input", None)
    scenario = getattr(args, "scenario", None)
    max_frames = getattr(args, "max_frames", None)
    quiet = getattr(args, "quiet", False)

    if not input_path and not scenario:
        print("ERROR: replay needs --input PATH.events.jsonl or --scenario NAME",
              file=sys.stderr)
        return 2

    try:
        recorded = recorded_trace(input_path, max_frames) if input_path else None
        replayed = scenario_trace(scenario, max_frames) if scenario else None
    except (DatasetError, ScenarioError) as exc:
        print("ERROR: {0}".format(exc), file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print("ERROR: {0}".format(exc), file=sys.stderr)
        return 2

    if recorded is not None and replayed is not None:
        return _report_comparison(recorded, replayed, quiet)

    entries = recorded if recorded is not None else replayed
    label = input_path if recorded is not None else "scenario:" + str(scenario)
    return _report_trace(entries, label, quiet)


def _report_comparison(recorded: List[dict], replayed: List[dict],
                       quiet: bool) -> int:
    print("Determinism check | recorded={0} frames | replayed={1} frames".format(
        len(recorded), len(replayed)))
    position = first_difference(recorded, replayed)
    if position is None:
        print("MATCH  identical frame, action and reason on every frame")
        return 0

    print("MISMATCH at index {0}".format(position), file=sys.stderr)
    if position < min(len(recorded), len(replayed)):
        print("  recorded: " + format_change(recorded[position]),
              file=sys.stderr)
        print("  replayed: " + format_change(replayed[position]),
              file=sys.stderr)
    else:
        print("  traces differ in length", file=sys.stderr)
    return 1


def _report_trace(entries: List[dict], label: str, quiet: bool) -> int:
    if not entries:
        print("ERROR: {0} contains no frames".format(label), file=sys.stderr)
        return 2

    print("Replay: {0} | {1} frames | {2}".format(
        label, len(entries), action_counts(entries)))
    if not quiet:
        for entry in action_changes(entries):
            print(format_change(entry))
    return 0


__all__ = [
    "action_changes",
    "action_counts",
    "first_difference",
    "format_change",
    "main_replay",
    "recorded_trace",
    "scenario_trace",
    "scenario_names",
]
