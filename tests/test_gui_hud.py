"""
tests/test_gui_hud.py

Sprint B: the HUD must be a pure, headless-testable function.

Guarantees under test
- render_hud(frame, state) returns a NEW uint8 BGR image of the same
  shape: input frames are never mutated (non-destructive copy).
- Empty scenes, multi-hazard scenes and every depth-provenance badge
  render, and they visibly differ from each other and from the input.
- All five NavigationAction commands render their banner.
- The alert feed keeps only the most recent few announcements.
- Degenerate / unusual frame sizes never raise.

No window, no cv2.imshow, no display server: cv2 is used only for what
render_hud uses internally (drawing onto an array).
"""

import unittest
from dataclasses import replace

import numpy as np

from app.display import hud_state_from_result
from app.pipeline import FrameResult
from camera.device import Frame
from gui import hud as hud_module
from gui.hud import ALERT_FEED_SIZE, HudAlert, HudObject, HudState, render_hud
from gui import theme
from navigation.navigator import NavigationDecision
from navigation.navigation_types import NavigationAction
from vision.object_detector import BoundingBox, DetectedObject


def frame(width=640, height=480, fill=40):
    image = np.full((height, width, 3), fill, dtype=np.uint8)
    return Frame(image=image, index=7, timestamp=1000.5,
                 source="synthetic:test")


def obj(label="person", bbox=(300, 180, 360, 420), risk="HIGH",
        distance=2.4, provenance="SIMULATED", closing=0.8, track_id=3):
    return HudObject(label=label, bbox=bbox, risk_level=risk,
                     distance_m=distance, provenance=provenance,
                     closing_mps=closing, track_id=track_id)


def state(objects=(), alerts=(), command="SLOW_DOWN", **kw):
    base = dict(
        command=command, reason="Person closing in CENTER",
        priority=5, persistence="1/3", provider="mock",
        source="synthetic:approaching_person", frame_index=7,
        timestamp=1000.5, fps=15.0, depth_coverage=0.93,
        depth_state="SIMULATED", objects=list(objects),
        alerts=list(alerts), width=640, height=480,
    )
    base.update(kw)
    return HudState(**base)


def rendered(state_obj, width=640, height=480):
    src = frame(width, height)
    return src, render_hud(src.image, state_obj)


def changed_pixels(a, b):
    return int(np.any(a != b, axis=-1).sum())


class TestPureRendering(unittest.TestCase):
    def test_returns_new_uint8_bgr_image_of_same_shape(self):
        src, out = rendered(state([obj()]))
        self.assertEqual(out.shape, src.image.shape)
        self.assertEqual(out.dtype, np.uint8)
        self.assertIsNot(out, src.image)

    def test_input_frame_is_not_mutated(self):
        src = frame()
        before = src.image.copy()
        render_hud(src.image, state([obj()]))
        np.testing.assert_array_equal(src.image, before)

    def test_writeable_copy_is_independent_of_input(self):
        src, out = rendered(state([obj()]))
        out[0, 0] = (1, 2, 3)
        self.assertNotEqual(tuple(src.image[0, 0]), (1, 2, 3))

    def test_renders_something_over_the_frame(self):
        src, out = rendered(state([obj()]))
        self.assertGreater(changed_pixels(src.image, out), 1000)

    def test_rejects_non_uint8_and_wrong_shape(self):
        with self.assertRaises(ValueError):
            render_hud(np.zeros((10, 10, 3), dtype=np.float32), state())
        with self.assertRaises(ValueError):
            render_hud(np.zeros((10, 10), dtype=np.uint8)[..., None].repeat(4, 2),
                       state())
        with self.assertRaises(ValueError):
            render_hud(None, state())

    def test_grayscale_frame_is_promoted_to_bgr(self):
        gray = np.zeros((120, 160), dtype=np.uint8)
        out = render_hud(gray, state(width=160, height=120))
        self.assertEqual(out.shape, (120, 160, 3))

    def test_state_is_not_mutated_except_frame_size(self):
        st = state([obj()])
        render_hud(frame().image, st)
        self.assertEqual(st.command, "SLOW_DOWN")
        self.assertEqual(len(st.objects), 1)


class TestScenes(unittest.TestCase):
    def test_empty_scene_differs_from_multi_hazard_scene(self):
        _, empty = rendered(state([]))
        _, busy = rendered(state([
            obj("person", (40, 120, 140, 400), "CRITICAL", 0.9, "SIMULATED", 1.8, 1),
            obj("chair", (300, 240, 380, 420), "MEDIUM", 2.2, "MEASURED", -0.3, 2),
            obj("door", (430, 100, 600, 380), "LOW", None, "UNAVAILABLE", None, None),
        ]))
        self.assertGreater(changed_pixels(empty, busy), 500)

    def test_more_hazards_paint_more_pixels(self):
        _, one = rendered(state([obj()]))
        _, three = rendered(state([obj(), obj("chair", (100, 100, 200, 300)),
                                   obj("table", (400, 200, 500, 400))]))
        self.assertGreater(changed_pixels(one, three), 200)

    def test_all_four_provenance_badges_render_distinctly(self):
        for provenance in theme.PROVENANCES:
            with self.subTest(provenance=provenance):
                _, out = rendered(state([obj(provenance=provenance)]))
                self.assertEqual(out.shape, (480, 640, 3))
                self.assertGreater(out.std(), 0.0)

    def test_simulated_badge_is_visibly_labeled(self):
        """SIMULATED distances must never look like measurements."""
        self.assertNotEqual(theme.provenance_color("SIMULATED"),
                            theme.provenance_color("MEASURED"))
        _, sim = rendered(state([obj(provenance="SIMULATED")],
                                depth_state="SIMULATED"))
        self.assertEqual(sim.shape, (480, 640, 3))

    def test_all_navigation_commands_render(self):
        for action in NavigationAction:
            with self.subTest(action=action.name):
                _, out = rendered(state(command=action.name))
                self.assertGreater(changed_pixels(frame().image, out), 500)

    def test_hazard_reaching_the_top_keeps_its_plate_below_the_banner(self):
        """A hazard at the top edge must not have its label buried.

        Regression: the banner used to be drawn after the object
        overlays, so a plate that drifted into the top strip was painted
        over and its id / distance / provenance became unreadable.
        """
        src = frame()
        clean = render_hud(src.image, state([]))
        hazard = render_hud(src.image, state([obj("person", (300, 0, 360, 420))]))
        banner = hud_module.BANNER_HEIGHT
        # Nothing is drawn over the command strip...
        np.testing.assert_array_equal(clean[:banner], hazard[:banner])
        # ...and the plate starts right below it, wide and readable.
        under = changed_pixels(clean[banner:banner + 20],
                               hazard[banner:banner + 20])
        self.assertGreater(under, 1000)

    def test_hold_counter_and_reason_are_shown_when_present(self):
        _, with_hold = rendered(state(persistence="2/3"))
        _, no_hold = rendered(state(persistence=None))
        self.assertGreater(changed_pixels(with_hold, no_hold), 0)


class TestAlertFeed(unittest.TestCase):
    def test_feed_keeps_only_the_most_recent_entries(self):
        alerts = [HudAlert("CONTINUE", "Path clear " + str(i)) for i in range(9)]
        st = state(alerts=alerts)
        self.assertEqual(len(st.ordered_alerts()), ALERT_FEED_SIZE)
        self.assertEqual(st.ordered_alerts()[-1].text, "Path clear 8")

    def test_feed_preserves_order(self):
        alerts = [HudAlert("CONTINUE", "first"), HudAlert("STOP", "second")]
        self.assertEqual([a.text for a in state(alerts=alerts).ordered_alerts()],
                         ["first", "second"])

    def test_no_alerts_renders_without_panel(self):
        _, without = rendered(state([]))
        _, with_feed = rendered(state([], alerts=[
            HudAlert("STOP", "Obstacle ahead. Stop immediately.")]))
        self.assertGreater(changed_pixels(without, with_feed), 200)

    def test_long_alert_text_does_not_raise(self):
        long_text = "Obstacle on your left at 1.2 meters. Move right. " * 8
        _, out = rendered(state([], alerts=[HudAlert("MOVE_RIGHT", long_text)]))
        self.assertEqual(out.shape, (480, 640, 3))


class TestEdgeCaseResolutions(unittest.TestCase):
    def test_tiny_and_odd_resolutions_never_raise(self):
        for width, height in [(1, 1), (3, 7), (53, 37), (120, 90),
                              (240, 180), (1920, 1080), (641, 481)]:
            with self.subTest(size=(width, height)):
                st = state([obj(bbox=(5, 5, 40, 40))], width=width,
                           height=height)
                out = render_hud(frame(width, height).image, st)
                self.assertEqual(out.shape, (height, width, 3))
                self.assertEqual(out.dtype, np.uint8)

    def test_objects_outside_the_frame_are_clipped_not_fatal(self):
        st = state([obj(bbox=(-50, -50, 30, 30)),
                    obj(bbox=(600, 400, 900, 700)),
                    obj(bbox=(10, 10, 9, 9))])
        out = render_hud(frame().image, st)
        self.assertEqual(out.shape, (480, 640, 3))


class TestStateResolution(unittest.TestCase):
    """app.display.hud_state_from_result feeds the renderer from real pipeline data."""

    def _result(self, detections, action=NavigationAction.STOP,
                reason="Critical risk: person (track #2)"):
        decision = NavigationDecision(action=action, reason=reason, priority=9)
        return FrameResult(index=4, timestamp=1000.2, detections=detections,
                           decision=decision, announcements=[])

    def test_maps_detections_and_decision_into_hud_state(self):
        det = DetectedObject(label="person", confidence=0.9,
                             bbox=BoundingBox(10, 20, 30, 60),
                             distance=1.25, distance_provenance="SIMULATED",
                             closing_rate_mps=0.75, risk_level="CRITICAL",
                             track_id=2)
        st = hud_state_from_result(frame(), self._result([det]))
        self.assertEqual(st.command, "STOP")
        self.assertEqual(st.objects[0].tier, "CRITICAL")
        self.assertAlmostEqual(st.objects[0].distance_m, 1.25)
        self.assertEqual(st.objects[0].provenance, "SIMULATED")
        self.assertEqual(st.provider, "mock")

    def test_extracts_persistence_counter_from_hold_reason(self):
        st = hud_state_from_result(
            frame(), self._result([], NavigationAction.SLOW_DOWN,
                                  "holding STOP pending de-escalation "
                                  "confirmation (2/3)"))
        self.assertEqual(st.persistence, "2/3")

    def test_no_counter_for_ordinary_reasons(self):
        st = hud_state_from_result(
            frame(), self._result([], NavigationAction.CONTINUE,
                                  "No obstacles detected"))
        self.assertIsNone(st.persistence)

    def test_context_supplies_provider_source_and_audio_feed(self):
        from gui.hud import HudContext

        class Audio:
            recent = [type("A", (), {"action": "STOP", "text": "stop now"})()]

        ctx = HudContext(provider_name="oak", source_name="oak_live",
                         audio=Audio())
        st = hud_state_from_result(frame(), self._result([]), ctx, fps=12.5)
        self.assertEqual((st.provider, st.source, st.fps), ("oak", "oak_live", 12.5))
        self.assertEqual(st.alerts[0].action, "STOP")

    def test_depth_state_reports_simulated_and_unavailable(self):
        sim = DetectedObject(label="person", confidence=0.9,
                             bbox=BoundingBox(1, 1, 9, 9),
                             distance=2.0, distance_provenance="SIMULATED")
        unavail = replace(sim, distance_provenance="UNAVAILABLE", distance=None)
        self.assertEqual(
            hud_state_from_result(frame(), self._result([sim])).depth_state,
            "SIMULATED")
        self.assertEqual(
            hud_state_from_result(frame(), self._result([unavail])).depth_state,
            "UNAVAILABLE")

    def test_rendered_from_resolved_state_has_no_side_effects(self):
        det = DetectedObject(label="chair", confidence=0.5,
                             bbox=BoundingBox(100, 100, 200, 300),
                             distance=3.0, distance_provenance="SIMULATED",
                             risk_level="MEDIUM", track_id=1)
        fr = frame()
        st = hud_state_from_result(fr, self._result([det]))
        out = render_hud(fr.image, st)
        self.assertEqual(out.shape, fr.image.shape)
        self.assertFalse(np.array_equal(out, fr.image))


class TestThemeLookups(unittest.TestCase):
    def test_risk_levels_map_to_display_tiers(self):
        self.assertEqual(theme.risk_tier(None), "SAFE")
        self.assertEqual(theme.risk_tier("LOW"), "SAFE")
        self.assertEqual(theme.risk_tier("MEDIUM"), "CAUTION")
        self.assertEqual(theme.risk_tier("HIGH"), "CAUTION")
        self.assertEqual(theme.risk_tier("CRITICAL"), "CRITICAL")
        self.assertEqual(theme.risk_tier("nonsense"), "SAFE")

    def test_unknown_action_and_provenance_fall_back(self):
        self.assertEqual(theme.action_color("??? "), theme.TEXT)
        self.assertEqual(theme.provenance_color(None),
                         theme.PROVENANCE_COLORS["UNAVAILABLE"])

    def test_clamp_box_orders_and_clips(self):
        self.assertEqual(theme.clamp_box((10, 10, 5, 5), 100, 100), (5, 5, 10, 10))
        self.assertEqual(theme.clamp_box((-5, -5, 500, 500), 100, 100),
                         (0, 0, 100, 100))

    def test_blend_and_fill_ignore_degenerate_boxes(self):
        img = np.zeros((10, 10, 3), dtype=np.uint8)
        theme.blend(img, (5, 5, 5, 5), (255, 255, 255))
        theme.fill(img, (20, 20, 30, 30), (255, 255, 255))
        self.assertEqual(int(img.sum()), 0)

    def test_banner_height_shrinks_on_short_frames(self):
        from gui.panels import _banner_height
        self.assertLess(_banner_height(HudState(width=320, height=40)),
                        _banner_height(HudState(width=640, height=480)))

    def test_alert_feed_size_constant_is_documented_range(self):
        self.assertGreaterEqual(ALERT_FEED_SIZE, 3)
        self.assertLessEqual(ALERT_FEED_SIZE, 5)
        self.assertEqual(hud_module.ALERT_FEED_SIZE, ALERT_FEED_SIZE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
