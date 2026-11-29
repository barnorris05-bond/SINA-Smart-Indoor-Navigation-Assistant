"""
tests/test_golden_trace.py

Sprint C golden-trace regression: the REAL chain

    RiskEstimator -> DistanceNavigator -> TemporalNavigator -> AudioManager

driven over a built-in synthetic scenario, with the expected stabilized
sequence pinned. This is the regression that catches a change in risk
thresholds, hysteresis, or announcement gating - the behaviour the
user actually hears.

Recorded golden sequences (this repository, SIMULATED depth, 15 fps):

    approaching_person   CONTINUE x43 -> SLOW_DOWN x18 -> STOP x29
    corridor_clear       CONTINUE x60
    crossing_chair       MOVE_RIGHT x22 -> SLOW_DOWN x30 -> MOVE_LEFT x23
    static_hazards       MOVE_RIGHT x45

The assertions below state the INVARIANTS of those traces (escalation
order, no STOP flapping, cooldown rate, directional avoidance) rather
than every frame index, so a legitimate threshold retune that keeps the
safety semantics does not require rewriting the golden file.
"""

import unittest

from app.pipeline import FrameClock, SinaPipeline
from audio.audio_manager import build_audio_manager
from config.temporal_navigation import DEESCALATION_CONFIRM_FRAMES
from depth.provider_factory import build_provider
from simulation.scenarios import get_scenario
from simulation.source import SyntheticSource
from simulation.stubs import TruthDetector


class Recording:
    """One scenario run, with everything the assertions need."""

    def __init__(self, name):
        scenario = get_scenario(name)
        self.source = SyntheticSource(scenario)
        self.clock = FrameClock()
        self.provider = build_provider("mock", mock_mode="depthmap",
                                       clock=self.clock)
        self.audio = build_audio_manager("console", clock=self.clock)
        self.pipeline = SinaPipeline(TruthDetector(), self.provider,
                                     self.audio, clock=self.clock)
        self.actions = []
        self.announced = []
        self.risks = []

    def run(self):
        self.source.open()
        self.pipeline.start()
        try:
            while True:
                frame = self.source.read()
                if frame is None:
                    break
                result = self.pipeline.process(frame)
                self.actions.append(result.decision.action.name)
                self.announced.extend(a.action for a in result.announcements)
                self.risks.append([d.risk_level for d in result.detections])
        finally:
            self.pipeline.stop()
            self.source.close()
        return self


def run(name):
    return Recording(name).run()


def blocks(actions):
    """[(action, length), ...] for a flat action sequence."""
    out = []
    for action in actions:
        if out and out[-1][0] == action:
            out[-1][1] += 1
        else:
            out.append([action, 1])
    return [(action, length) for action, length in out]


class TestApproachingPersonEscalation(unittest.TestCase):
    """
    A person walks straight at the camera from 5 m to 0.8 m in the
    CENTER lane: the displayed command must escalate and then hold.
    """

    @classmethod
    def setUpClass(cls):
        cls.rec = run("approaching_person")

    def test_full_scenario_is_processed(self):
        self.assertEqual(len(self.rec.actions), 90)
        self.assertEqual(self.rec.source.name,
                         "synthetic:approaching_person")

    def test_starts_clear(self):
        self.assertEqual(self.rec.actions[0], "CONTINUE")

    def test_escalates_clear_to_slow_to_stop(self):
        first_slow = self.rec.actions.index("SLOW_DOWN")
        first_stop = self.rec.actions.index("STOP")
        self.assertLess(first_slow, first_stop,
                        "SLOW_DOWN must precede STOP as the object closes")

    def test_stop_is_terminal_for_the_scenario(self):
        first_stop = self.rec.actions.index("STOP")
        self.assertEqual(set(self.rec.actions[first_stop:]), {"STOP"},
                         "STOP must never relax while the obstacle closes")

    def test_stop_does_not_flap(self):
        first_stop = self.rec.actions.index("STOP")
        self.assertEqual(self.rec.actions[first_stop + 1], "STOP")

    def test_escalation_is_immediate_on_appearance(self):
        """Rule 4: a more severe candidate is adopted the frame it appears."""
        first_stop = self.rec.actions.index("STOP")
        self.assertNotEqual(self.rec.actions[first_stop - 1], "STOP")
        self.assertIn("CRITICAL", self.rec.risks[first_stop],
                      "the STOP frame should carry the CRITICAL risk stamp")

    def test_no_unexplained_action_outside_the_golden_set(self):
        self.assertEqual(set(self.rec.actions),
                         {"CONTINUE", "SLOW_DOWN", "STOP"})

    def test_announcements_are_gated_not_per_frame(self):
        """Cooldowns: 90 frames must not produce 90 utterances."""
        self.assertLessEqual(len(self.rec.announced), 8)
        self.assertGreaterEqual(len(self.rec.announced), 2)

    def test_announcement_sequence_follows_the_decisions(self):
        self.assertEqual(self.rec.announced[0], "CONTINUE")
        self.assertIn("STOP", self.rec.announced)
        self.assertEqual(self.rec.audio.recent[-1].action,
                         self.rec.actions[-1])

    def test_announced_text_is_human_readable(self):
        for announcement in self.rec.audio.recent:
            self.assertTrue(announcement.text)
            self.assertRegex(announcement.text, r"[A-Za-z]")


class TestCorridorClear(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rec = run("corridor_clear")

    def test_never_escalates(self):
        self.assertEqual(set(self.rec.actions), {"CONTINUE"})

    def test_announces_at_most_once(self):
        self.assertLessEqual(len(self.rec.announced), 1)


class TestDirectionalAvoidance(unittest.TestCase):
    """crossing_chair: a lateral threat must be avoided, never STOPped."""

    @classmethod
    def setUpClass(cls):
        cls.rec = run("crossing_chair")

    def test_uses_both_directions(self):
        self.assertIn("MOVE_RIGHT", self.rec.actions)
        self.assertIn("MOVE_LEFT", self.rec.actions)

    def test_lateral_hazard_never_stops_the_user(self):
        self.assertNotIn("STOP", self.rec.actions)

    def test_direction_change_requires_persistence(self):
        """Rule 6: a flip needs ACTION_CHANGE_CONFIRM_FRAMES candidates."""
        b = blocks(self.rec.actions)
        self.assertGreaterEqual(len(b), 3)
        for _, length in b[1:]:
            self.assertGreater(length, 1,
                               "no single-frame action flicker is displayed")


class TestDeescalationPersistence(unittest.TestCase):
    """
    mixed ends with STOP followed by a single CONTINUE: de-escalation
    is confirmed before it is displayed (rule 5).
    """

    @classmethod
    def setUpClass(cls):
        cls.rec = run("mixed")

    def test_stop_appears_and_then_relaxes(self):
        self.assertIn("STOP", self.rec.actions)
        self.assertEqual(self.rec.actions[-1], "CONTINUE")

    def test_stop_block_is_longer_than_the_confirmation_window(self):
        b = blocks(self.rec.actions)
        stop_blocks = [length for action, length in b if action == "STOP"]
        self.assertTrue(stop_blocks)
        self.assertGreaterEqual(max(stop_blocks),
                                DEESCALATION_CONFIRM_FRAMES)

    def test_relaxation_happens_exactly_once_at_the_end(self):
        first_stop = self.rec.actions.index("STOP")
        after = self.rec.actions[first_stop:]
        self.assertEqual(after.count("CONTINUE"), 1)
        self.assertEqual(self.rec.actions.index("CONTINUE", first_stop),
                         len(self.rec.actions) - 1)


class TestStaticHazards(unittest.TestCase):
    def test_static_side_hazard_produces_a_steady_direction(self):
        rec = run("static_hazards")
        self.assertEqual(set(rec.actions), {"MOVE_RIGHT"})
        self.assertLessEqual(len(rec.announced), 3)


class TestDeterminism(unittest.TestCase):
    def test_same_scenario_twice_gives_identical_actions(self):
        first = run("approaching_person").actions
        second = run("approaching_person").actions
        self.assertEqual(first, second)

    def test_different_scenarios_differ(self):
        self.assertNotEqual(run("corridor_clear").actions,
                            run("approaching_person").actions)


if __name__ == "__main__":
    unittest.main(verbosity=2)
