"""
tests/test_app_pipeline.py

End-to-end tests of SinaPipeline + run_loop over the deterministic
synthetic scenarios. The REAL tracker/fusion/motion/risk/temporal
navigator/announcer run; only the detector (TruthDetector), depth
provider (synthetic depth map) and speech (log-only) are stand-ins.
No OpenCV, DepthAI, YOLO or PyTorch involved.
"""

import unittest

from app.pipeline import FrameClock, SinaPipeline
from app.runner import ChangeReporter, RunStats, run_loop
from vision.object_detector import BoundingBox, DetectedObject, ObjectDetector
from audio.audio_manager import build_audio_manager
from navigation.navigation_types import NavigationAction
from simulation.scenarios import get_scenario
from simulation.source import SyntheticSource
from simulation.stubs import NullDetector, SyntheticDepthProvider, TruthDetector


def run_scenario(name, audio_mode="console", collect=False):
    clock = FrameClock()
    src = SyntheticSource(get_scenario(name))
    pipe = SinaPipeline(TruthDetector(), SyntheticDepthProvider(clock=clock),
                        build_audio_manager(audio_mode, clock=clock), clock=clock)
    results = []
    src.open()
    pipe.start()
    try:
        stats = run_loop(src, pipe, reporter=results.append if collect else None)
    finally:
        pipe.stop()
        src.close()
    return stats, results


def actions(results):
    return [r.decision.action for r in results]


class TestScenarioBehaviour(unittest.TestCase):
    def test_clear_corridor_only_continues_and_has_no_objects(self):
        stats, res = run_scenario("corridor_clear", collect=True)
        self.assertEqual(set(actions(res)), {NavigationAction.CONTINUE})
        self.assertEqual(stats.detections, 0)

    def test_approaching_person_escalates_continue_slow_stop(self):
        _, res = run_scenario("approaching_person", collect=True)
        seq = []
        for a in actions(res):
            if not seq or seq[-1] != a:
                seq.append(a)
        self.assertEqual(seq, [NavigationAction.CONTINUE, NavigationAction.SLOW_DOWN,
                               NavigationAction.STOP])
        stop_idx = actions(res).index(NavigationAction.STOP)
        self.assertGreater(stop_idx, 30)               # not a premature stop

    def test_stop_is_announced_with_priority(self):
        stats, res = run_scenario("approaching_person", collect=True)
        texts = [(r.index, a.action) for r in res for a in r.announcements]
        self.assertIn("STOP", [a for _, a in texts])
        # the STOP announcement happens on (or just after) the STOP decision
        first_stop = actions(res).index(NavigationAction.STOP)
        stop_ann = min(i for i, a in texts if a == "STOP")
        self.assertLessEqual(abs(stop_ann - first_stop), 1)

    def test_crossing_chair_moves_away_from_chair_side(self):
        _, res = run_scenario("crossing_chair", collect=True)
        acts = set(actions(res))
        self.assertIn(NavigationAction.MOVE_RIGHT, acts)   # chair on LEFT
        self.assertIn(NavigationAction.MOVE_LEFT, acts)    # chair on RIGHT
        self.assertIn(NavigationAction.SLOW_DOWN, acts)    # chair ahead

    def test_static_hazards_three_objects_tracked_with_stable_ids(self):
        _, res = run_scenario("static_hazards", collect=True)
        ids = {(d.label, d.track_id) for r in res for d in r.detections}
        self.assertEqual(len(ids), 3)                      # one stable id per object

    def test_mixed_scenario_full_sequence_ends_clear(self):
        _, res = run_scenario("mixed", collect=True)
        acts = set(actions(res))
        for expected in (NavigationAction.STOP, NavigationAction.SLOW_DOWN,
                         NavigationAction.MOVE_LEFT, NavigationAction.MOVE_RIGHT):
            self.assertIn(expected, acts)
        self.assertEqual(res[-1].decision.action, NavigationAction.CONTINUE)


class TestProvenanceAndDeterminism(unittest.TestCase):
    def test_every_distance_is_labelled_simulated(self):
        stats, res = run_scenario("mixed", collect=True)
        provs = {d.distance_provenance for r in res for d in r.detections}
        self.assertEqual(provs, {"SIMULATED"})
        self.assertEqual(set(stats.provenance), {"SIMULATED"})
        self.assertTrue(all(d.distance is not None
                            for r in res for d in r.detections))

    def test_measured_distances_match_scenario_truth(self):
        sc = get_scenario("approaching_person")
        _, res = run_scenario("approaching_person", collect=True)
        for r in res[:70:10]:
            truth = sc.states_at(r.index)[0].distance_m
            self.assertAlmostEqual(r.detections[0].distance, truth, delta=0.05)

    def test_two_runs_are_identical(self):
        def trace():
            _, res = run_scenario("mixed", collect=True)
            return [(r.index, r.decision.action.name, r.decision.reason,
                     [(d.track_id, d.distance_provenance, d.risk_level,
                       d.motion_state) for d in r.detections],
                     [a.text for a in r.announcements]) for r in res]
        self.assertEqual(trace(), trace())

    def test_motion_estimator_sees_the_person_approaching(self):
        _, res = run_scenario("approaching_person", collect=True)
        states = {d.motion_state for r in res for d in r.detections}
        self.assertIn("APPROACHING", states)


class TestRunLoop(unittest.TestCase):
    def test_max_frames_and_stats(self):
        clock = FrameClock()
        src = SyntheticSource(get_scenario("approaching_person"))
        pipe = SinaPipeline(TruthDetector(), SyntheticDepthProvider(clock=clock),
                            build_audio_manager("off", clock=clock), clock=clock)
        src.open()
        stats = run_loop(src, pipe, max_frames=10)
        self.assertEqual(stats.frames, 10)
        self.assertEqual(pipe.frames_processed, 10)
        self.assertEqual(stats.announcements, 0)            # audio off
        self.assertIn("10 frames", stats.format())

    def test_display_can_stop_the_loop(self):
        class QuitAfter3:
            n = 0
            def show(self, frame, result, wait_ms=1):
                self.n += 1
                return self.n < 3
        clock = FrameClock()
        src = SyntheticSource(get_scenario("mixed"))
        pipe = SinaPipeline(NullDetector(), SyntheticDepthProvider(clock=clock),
                            build_audio_manager("off", clock=clock), clock=clock)
        src.open()
        stats = run_loop(src, pipe, display=QuitAfter3())
        self.assertEqual(stats.frames, 3)

    def test_change_reporter_prints_only_on_change(self):
        lines = []
        _, res = run_scenario("approaching_person", collect=True)
        rep = ChangeReporter(lines.append)
        for r in res:
            rep(r)
        self.assertEqual(len(lines), 3)
        self.assertIn("STOP", lines[-1])

    def test_pipeline_runs_without_frame_consumers(self):
        # plain detector/provider (no ingest hook) still works
        from depth.mock_provider import MockDepthProvider
        clock = FrameClock()
        src = SyntheticSource(get_scenario("static_hazards"))
        pipe = SinaPipeline(NullDetector(), MockDepthProvider(clock=clock),
                            build_audio_manager("off", clock=clock), clock=clock)
        src.open()
        stats = run_loop(src, pipe)
        self.assertEqual(stats.frames, 45)

    def test_pipeline_marks_low_confidence_only_observations_and_degrades_guidance(self):
        class LowConfidenceDetector(ObjectDetector):
            provenance = "MODEL"
            source_id = "fixture-model"

            def load_model(self):
                pass

            def detect(self, frame):
                return [DetectedObject(
                    "person", 0.4, BoundingBox(100, 100, 200, 300),
                )]

        clock = FrameClock()
        src = SyntheticSource(get_scenario("corridor_clear"))
        src.open()
        frame = src.read()
        pipe = SinaPipeline(
            LowConfidenceDetector(),
            SyntheticDepthProvider(clock=clock),
            build_audio_manager("off", clock=clock),
            clock=clock,
        )
        result = pipe.process(frame)

        self.assertEqual(result.detection_provenance, "MODEL")
        self.assertEqual(result.detection_status, "FILTERED")
        self.assertEqual(result.model_status, "AVAILABLE")
        self.assertEqual(result.detections, [])
        self.assertEqual(result.decision.action, NavigationAction.SLOW_DOWN)
        self.assertIn("low-confidence", result.decision.reason)
        self.assertIsNotNone(result.inference_ms)
        self.assertIsNotNone(result.processing_ms)
        pipe.stop()
        src.close()

    def test_pipeline_does_not_report_continue_when_detector_is_unavailable(self):
        clock = FrameClock()
        src = SyntheticSource(get_scenario("corridor_clear"))
        src.open()
        frame = src.read()
        pipe = SinaPipeline(
            NullDetector(),
            SyntheticDepthProvider(clock=clock),
            build_audio_manager("off", clock=clock),
            clock=clock,
        )
        result = pipe.process(frame)

        self.assertEqual(result.detection_status, "UNAVAILABLE")
        self.assertEqual(result.decision.action, NavigationAction.SLOW_DOWN)
        self.assertIn("no navigation assessment", result.decision.reason)
        pipe.stop()
        src.close()

    def test_empty_model_output_does_not_claim_a_clear_path(self):
        class EmptyModel(ObjectDetector):
            provenance = "MODEL"
            source_id = "fixture-model"

            def load_model(self):
                pass

            def detect(self, frame):
                return []

        clock = FrameClock()
        src = SyntheticSource(get_scenario("corridor_clear"))
        src.open()
        pipeline = SinaPipeline(
            EmptyModel(),
            SyntheticDepthProvider(clock=clock),
            build_audio_manager("off", clock=clock),
            clock=clock,
        )
        result = pipeline.process(src.read())

        self.assertEqual(result.detection_status, "EMPTY")
        self.assertEqual(result.model_status, "AVAILABLE")
        self.assertEqual(result.decision.action, NavigationAction.SLOW_DOWN)
        self.assertIn("path clearance is not established", result.decision.reason)
        pipeline.stop()
        src.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
