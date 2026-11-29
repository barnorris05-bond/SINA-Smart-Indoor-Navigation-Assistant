"""
tests/test_sprint4_logic.py

Sprint 4 architectural logic (DetectionManager + legacy spatial Navigator),
converted from the old root-level print script into assertions.
Python 3.10+ compatible (no nested same-quote f-strings). Runs standalone
(`python -m unittest tests.test_sprint4_logic`) or under pytest.

The expected decisions are the behaviour the Sprint 4 runner printed
(characterization of the existing policy - not a new policy).
"""

import unittest

from navigation.navigation_types import NavigationAction
from navigation.navigator import Navigator
from vision.detection_manager import DetectionManager
from vision.object_detector import BoundingBox, DetectedObject

FRAME_W = 1280  # simulated standard HD width


def _decide(raw):
    enriched = DetectionManager().process(raw, frame_width=FRAME_W)
    return enriched, Navigator().decide(enriched)


def _obj(label, conf, x1, y1, x2, y2):
    return DetectedObject(label=label, confidence=conf,
                          bbox=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2))


class TestSprint4Scenarios(unittest.TestCase):
    def test_empty_environment(self):
        enriched, decision = _decide([])
        self.assertEqual(enriched, [])
        self.assertEqual(decision.action, NavigationAction.CONTINUE)

    def test_person_center_block_stops(self):
        enriched, decision = _decide([_obj("person", 0.95, 500, 100, 700, 600)])
        self.assertEqual(enriched[0].region, "CENTER")
        self.assertEqual(decision.action, NavigationAction.STOP)

    def test_harmless_bottle_center_slows_but_does_not_stop(self):
        _, decision = _decide([_obj("bottle", 0.88, 550, 400, 650, 500)])
        self.assertEqual(decision.action, NavigationAction.SLOW_DOWN)

    def test_chair_left_moves_right(self):
        enriched, decision = _decide([_obj("chair", 0.91, 100, 100, 300, 400)])
        self.assertEqual(enriched[0].region, "LEFT")
        self.assertEqual(decision.action, NavigationAction.MOVE_RIGHT)

    def test_cascade_center_bottle_handled_before_left_person(self):
        enriched, decision = _decide([
            _obj("person", 0.92, 100, 100, 300, 400),   # LEFT, high priority
            _obj("bottle", 0.85, 550, 400, 650, 500),   # CENTER, low priority
        ])
        self.assertEqual(len(enriched), 2)
        self.assertEqual(decision.action, NavigationAction.SLOW_DOWN)


if __name__ == "__main__":
    unittest.main(verbosity=2)
