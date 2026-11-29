"""
tests/test_recording_roundtrip.py

Sprint C: `--record` -> `evaluation analyze` -> `evaluation replay`.

End-to-end checks that a simulated run emits structured telemetry that
the offline evaluation layer parses, and that a recording replayed
against its own scenario agrees frame by frame. Everything here runs
offline: synthetic source, mock depth, log-only audio.
"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from app.cli import main
from app.recording import SessionRecorder, events_path_for
from evaluation.__main__ import main as evaluation_main
from evaluation.analysis import load_jsonl_records
from evaluation.replay_cli import (first_difference, recorded_trace,
                                   scenario_trace)
from evaluation.reporting import load_jsonl_events
from evaluation.record import SCHEMA_VERSION, VALID_PROVENANCES


def run_main(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def record_scenario(directory, scenario="approaching_person", extra=()):
    """Run a scenario with --record into `directory`; return the paths."""
    records = Path(directory) / "session.jsonl"
    code, out, err = run_main("--scenario", scenario, "--headless",
                              "--no-audio", "--quiet",
                              "--record", str(records), *extra)
    return code, out, err, records, events_path_for(records)


class TestRecordAndAnalyze(unittest.TestCase):
    def test_run_emits_records_and_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err, records, events = record_scenario(tmp)
            self.assertEqual(code, 0, err)
            self.assertTrue(records.is_file())
            self.assertTrue(events.is_file())
            self.assertGreater(records.stat().st_size, 0)
            self.assertGreater(events.stat().st_size, 0)

    def test_records_parse_with_the_analysis_loader(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err, records, _ = record_scenario(tmp)
            self.assertEqual(code, 0, err)
            parsed = load_jsonl_records(records)
            self.assertEqual(len(parsed), 90)          # one object per frame
            for rec in parsed:
                self.assertEqual(rec.schema_version, SCHEMA_VERSION)
                self.assertIn(rec.distance_provenance, VALID_PROVENANCES)
                self.assertEqual(rec.scene_id, "synthetic:approaching_person")
                self.assertIsNone(rec.ground_truth_distance_m)

    def test_simulated_provenance_survives_the_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, records, _ = record_scenario(tmp)
            provenance = {r.distance_provenance for r in load_jsonl_records(records)}
            self.assertEqual(provenance, {"SIMULATED"})

    def test_events_parse_with_the_event_loader(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, _, events = record_scenario(tmp)
            parsed = load_jsonl_events(events)
            self.assertEqual(len(parsed), 90)
            self.assertEqual(parsed[0]["type"], "frame")
            self.assertIn("action", parsed[0])
            self.assertIn("objects", parsed[0])

    def test_analyze_cli_accepts_the_recorded_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, records, events = record_scenario(tmp)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = evaluation_main(["analyze", str(records),
                                        "--events", str(events)])
            self.assertEqual(code, 0)
            self.assertIn("Dataset: 90 records", out.getvalue())
            self.assertIn("SIMULATED", out.getvalue())

    def test_quiet_recording_prints_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _, _, _ = record_scenario(tmp)
            self.assertEqual(code, 0)
            self.assertEqual(out.strip(), "")

    def test_non_quiet_run_reports_both_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp) / "s.jsonl"
            code, out, _ = run_main("--scenario", "corridor_clear",
                                    "--headless", "--no-audio",
                                    "--record", str(records))
            self.assertEqual(code, 0)
            self.assertIn("Recorded 60 frames", out)
            self.assertIn("events", out)

    def test_clear_scenario_leaves_a_valid_empty_dataset(self):
        """No detections -> no records, but the file must still exist."""
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp) / "clear.jsonl"
            code, _, _ = run_main("--scenario", "corridor_clear", "--headless",
                                  "--no-audio", "--quiet",
                                  "--record", str(records))
            self.assertEqual(code, 0)
            self.assertTrue(records.is_file())
            self.assertEqual(load_jsonl_records(records), [])


class TestReplayCli(unittest.TestCase):
    def test_replay_recorded_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, _, events = record_scenario(tmp)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = evaluation_main(["replay", "--input", str(events)])
            self.assertEqual(code, 0)
            text = out.getvalue()
            self.assertIn("Replay:", text)
            self.assertIn("90 frames", text)
            self.assertIn("STOP", text)

    def test_replay_scenario_without_a_recording(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()):
            code = evaluation_main(["replay", "--scenario", "crossing_chair",
                                    "--quiet"])
        self.assertEqual(code, 0)
        self.assertIn("75 frames", out.getvalue())

    def test_replay_detects_determinism_between_recording_and_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, _, events = record_scenario(tmp)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = evaluation_main(["replay", "--input", str(events),
                                        "--scenario", "approaching_person",
                                        "--quiet"])
            self.assertEqual(code, 0)
            self.assertIn("MATCH", out.getvalue())

    def test_replay_mismatch_is_reported_and_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, _, events = record_scenario(tmp)   # approaching_person
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(err):
                code = evaluation_main(["replay", "--input", str(events),
                                        "--scenario", "corridor_clear",
                                        "--quiet"])
            self.assertEqual(code, 1)
            self.assertIn("MISMATCH", err.getvalue())

    def test_replay_requires_a_source(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = evaluation_main(["replay"])
        self.assertEqual(code, 2)
        self.assertIn("--input", err.getvalue())

    def test_replay_of_a_missing_file_is_a_clean_error(self):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(err):
            code = evaluation_main(["replay", "--input", "/no/such/file.jsonl"])
        self.assertEqual(code, 2)
        self.assertTrue(err.getvalue().startswith("ERROR:"))
        self.assertNotIn("Traceback", err.getvalue())

    def test_recorded_and_live_traces_are_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, _, events = record_scenario(tmp)
            recorded = recorded_trace(events)
            replayed = scenario_trace("approaching_person")
            self.assertIsNone(first_difference(recorded, replayed))


class TestSessionRecorderUnit(unittest.TestCase):
    def test_events_path_is_a_sibling_file(self):
        self.assertEqual(events_path_for("runs/a.jsonl").name, "a.events.jsonl")
        self.assertEqual(events_path_for("runs/a.jsonl").parent.name, "runs")

    def test_events_path_is_idempotent(self):
        already = events_path_for("runs/a.events.jsonl")
        self.assertEqual(already.name, "a.events.jsonl")

    def test_capture_writes_one_line_per_detection(self):
        from navigation.navigator import NavigationDecision
        from navigation.navigation_types import NavigationAction
        from vision.object_detector import BoundingBox, DetectedObject

        with tempfile.TemporaryDirectory() as tmp:
            recorder = SessionRecorder(Path(tmp) / "r.jsonl", "unit:test")
            decision = NavigationDecision(NavigationAction.CONTINUE, "clear", 10)
            det = DetectedObject(label="chair", confidence=0.5,
                                 bbox=BoundingBox(1, 2, 3, 4), region="LEFT",
                                 distance=2.0,
                                 distance_provenance="SIMULATED",
                                 distance_source="synthetic_depthmap",
                                 track_id=1)
            rows = recorder.capture(0, 1000.0, [det, det], decision)
            recorder.capture(1, 1000.06, [], decision)
            recorder.close()

            self.assertEqual(len(rows), 2)
            self.assertEqual(recorder.frames, 2)
            self.assertEqual(recorder.records_written, 2)
            self.assertEqual(len(load_jsonl_records(Path(tmp) / "r.jsonl")), 2)
            self.assertEqual(len(load_jsonl_events(
                Path(tmp) / "r.events.jsonl")), 2)
            self.assertIn("Recorded 2 frames", recorder.summary())

    def test_missing_parent_directories_are_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            nested = Path(tmp) / "a" / "b" / "r.jsonl"
            recorder = SessionRecorder(nested, "unit:nested")
            recorder.close()
            self.assertTrue(nested.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
