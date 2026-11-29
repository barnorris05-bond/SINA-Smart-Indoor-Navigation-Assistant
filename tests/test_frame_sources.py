"""
tests/test_frame_sources.py

Hardware-free tests for camera/device.py FrameSources and the synthetic
scene generator. OpenCV/DepthAI are replaced by tiny fakes injected into
sys.modules, so no real library is needed.
"""

import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from camera.device import (Frame, FrameConsumer, FrameSourceError,
                           ImageDirSource, OakFrameSource, VideoFileSource)
from simulation.scenarios import (Scenario, ScenarioError, TrackSpec,
                                  get_scenario, load_scenario, save_scenario,
                                  scenario_names)
from simulation.source import SyntheticSource, build_background
from simulation.stubs import NullDetector, SyntheticDepthProvider, TruthDetector
from depth.provider import DistanceProvenance


def _read_all(src):
    out = []
    while True:
        f = src.read()
        if f is None:
            return out
        out.append(f)


class FakeCapture:
    def __init__(self, path, n=4):
        self._n, self._i, self.opened = n, 0, True

    def isOpened(self):
        return self.opened

    def get(self, prop):
        return 10.0

    def read(self):
        if self._i >= self._n:
            return False, None
        self._i += 1
        return True, np.full((8, 8, 3), self._i, np.uint8)

    def set(self, prop, value):
        self._i = int(value)

    def release(self):
        self.opened = False


def fake_cv2(frames_in_video=4, images=None):
    m = types.ModuleType("cv2")
    m.CAP_PROP_FPS, m.CAP_PROP_POS_FRAMES = 5, 1
    m.VideoCapture = lambda p: FakeCapture(p, frames_in_video)
    images = images or {}
    m.imread = lambda p: images.get(Path(p).name)
    return m


class TestScenarios(unittest.TestCase):
    def test_all_builtins_valid_and_deterministic(self):
        self.assertGreaterEqual(len(scenario_names()), 5)
        for name in scenario_names():
            sc = get_scenario(name)
            a = _read_all(self._open(sc))
            b = _read_all(self._open(sc))
            self.assertEqual(len(a), sc.num_frames)
            for fa, fb in zip(a, b):
                np.testing.assert_array_equal(fa.image, fb.image)
                np.testing.assert_array_equal(fa.depth_mm, fb.depth_mm)
                self.assertEqual(fa.truth, fb.truth)
                self.assertEqual(fa.timestamp, fb.timestamp)

    @staticmethod
    def _open(sc, **kw):
        s = SyntheticSource(sc, **kw)
        s.open()
        return s

    def test_approaching_person_gets_closer_and_larger(self):
        sc = get_scenario("approaching_person")
        first, last = sc.states_at(0)[0], sc.states_at(sc.num_frames - 1)[0]
        self.assertGreater(first.distance_m, last.distance_m)
        area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
        self.assertGreater(area(last.bbox), area(first.bbox))

    def test_appear_and_vanish(self):
        sc = Scenario("t", 10, tracks=(TrackSpec(
            "chair", (10, 10, 100, 100), (10, 10, 100, 100), 2.0, 2.0,
            appear_frame=3, vanish_frame=6),))
        counts = [len(sc.states_at(i)) for i in range(10)]
        self.assertEqual(counts, [0, 0, 0, 1, 1, 1, 0, 0, 0, 0])

    def test_validation_rejects_bad_definitions(self):
        good = dict(label="person", start_bbox=(0, 0, 10, 10), end_bbox=(0, 0, 10, 10),
                    start_distance_m=1.0, end_distance_m=1.0)
        bad = [
            dict(good, start_bbox=(0, 0, 700, 10)),         # off frame
            dict(good, start_bbox=(10, 0, 5, 10)),          # x1 >= x2
            dict(good, start_distance_m=0.0),               # zero distance
            dict(good, end_distance_m=float("nan")),        # non-finite
            dict(good, confidence=1.5),
            dict(good, appear_frame=5, arrive_frame=2),
            dict(good, appear_frame=5, vanish_frame=5),
        ]
        for kw in bad:
            with self.assertRaises(ScenarioError, msg=str(kw)):
                Scenario("x", 20, tracks=(TrackSpec(**kw),))
        with self.assertRaises(ScenarioError):
            Scenario("x", 0)

    def test_json_roundtrip_and_errors(self):
        sc = get_scenario("mixed")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            save_scenario(sc, p)
            self.assertEqual(load_scenario(p), sc)
            p.write_text("{not json")
            with self.assertRaises(ScenarioError):
                load_scenario(p)
            p.write_text(json.dumps({"tracks": []}))       # missing num_frames
            with self.assertRaises(ScenarioError):
                load_scenario(p)
            with self.assertRaises(ScenarioError):
                load_scenario(Path(d) / "missing.json")

    def test_unknown_scenario_lists_choices(self):
        with self.assertRaises(ScenarioError) as cm:
            get_scenario("nope")
        self.assertIn("approaching_person", str(cm.exception))


class TestSyntheticSource(unittest.TestCase):
    def test_frame_contract(self):
        s = SyntheticSource(get_scenario("static_hazards"))
        s.open()
        f = s.read()
        self.assertEqual(f.image.shape, (400, 640, 3))
        self.assertEqual(f.image.dtype, np.uint8)
        self.assertEqual(f.depth_mm.shape, (400, 640))
        self.assertEqual(f.depth_mm.dtype, np.uint16)
        self.assertEqual(len(f.truth), 3)
        # objects sit at their scenario distance in the depth map
        t = next(t for t in f.truth if t.label == "chair")
        x1, y1, x2, y2 = t.bbox
        self.assertEqual(int(f.depth_mm[(y1 + y2) // 2, (x1 + x2) // 2]), 1500)

    def test_depth_gradient_floor_gets_closer_downward(self):
        _, depth = build_background(640, 400)
        col = depth[:, 320].astype(int)
        self.assertEqual(col[0], 8000)                 # far wall/ceiling
        self.assertLess(col[399], col[250])            # floor nearer at bottom
        self.assertTrue(np.all(np.diff(col[201:]) <= 0))

    def test_timestamps_and_eof_and_loop(self):
        sc = get_scenario("corridor_clear")
        s = SyntheticSource(sc)
        s.open()
        frames = _read_all(s)
        self.assertEqual(len(frames), 60)
        self.assertAlmostEqual(frames[1].timestamp - frames[0].timestamp, 1 / 15.0)
        self.assertIsNone(s.read())
        loop = SyntheticSource(sc, loop=True)
        loop.open()
        self.assertEqual([loop.read().index for _ in range(70)], list(range(70)))

    def test_read_before_open_returns_none(self):
        self.assertIsNone(SyntheticSource(get_scenario("mixed")).read())


class TestStubs(unittest.TestCase):
    def test_truth_detector_reports_ingested_truth(self):
        s = SyntheticSource(get_scenario("static_hazards"))
        s.open()
        f = s.read()
        det = TruthDetector()
        self.assertEqual(det.detect(f.image), [])       # nothing ingested yet
        self.assertIsInstance(det, FrameConsumer)
        det.ingest(f)
        labels = sorted(d.label for d in det.detect(f.image))
        self.assertEqual(labels, ["chair", "door", "table"])

    def test_null_detector(self):
        self.assertEqual(NullDetector().detect(np.zeros((4, 4, 3), np.uint8)), [])

    def test_depth_provider_is_simulated_never_measured(self):
        s = SyntheticSource(get_scenario("static_hazards"))
        s.open()
        f = s.read()
        p = SyntheticDepthProvider(clock=lambda: 5.0)
        m0 = p.get_measurement((10, 230, 190, 370), (400, 640))
        self.assertEqual(m0.provenance, DistanceProvenance.UNAVAILABLE)
        self.assertIsNone(m0.distance_m)
        p.ingest(f)
        m = p.get_measurement((10, 230, 190, 370), (400, 640))
        self.assertEqual(m.provenance, DistanceProvenance.SIMULATED)
        self.assertAlmostEqual(m.distance_m, 2.0, places=2)
        self.assertEqual(m.timestamp, 5.0)
        # off-frame box cannot be measured -> UNAVAILABLE, never invented
        m2 = p.get_measurement((900, 900, 950, 950), (400, 640))
        self.assertEqual(m2.provenance, DistanceProvenance.UNAVAILABLE)


class TestRecordedSources(unittest.TestCase):
    def test_video_missing_file(self):
        with self.assertRaises(FrameSourceError):
            VideoFileSource("/no/such/file.mp4").open()

    def test_video_reads_in_order_with_deterministic_timestamps(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(sys.modules, {"cv2": fake_cv2(4)}):
            p = Path(d) / "v.mp4"
            p.write_bytes(b"x")
            src = VideoFileSource(p)
            src.open()
            frames = _read_all(src)
            self.assertEqual([int(f.image[0, 0, 0]) for f in frames], [1, 2, 3, 4])
            self.assertEqual([f.index for f in frames], [0, 1, 2, 3])
            self.assertAlmostEqual(frames[2].timestamp, 0.2)   # 10 fps from fake
            self.assertEqual(src.fps, 10.0)
            src.close()

    def test_video_loop_restarts(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(sys.modules, {"cv2": fake_cv2(3)}):
            p = Path(d) / "v.mp4"
            p.write_bytes(b"x")
            src = VideoFileSource(p, loop=True)
            src.open()
            vals = [int(src.read().image[0, 0, 0]) for _ in range(7)]
            self.assertEqual(vals, [1, 2, 3, 1, 2, 3, 1])

    def test_image_dir_natural_order_skips_unreadable_and_eof(self):
        with tempfile.TemporaryDirectory() as d:
            names = ["f10.png", "f2.png", "f1.png", "bad.png", "notes.txt"]
            for n in names:
                (Path(d) / n).write_bytes(b"x")
            images = {n: np.full((4, 4, 3), i, np.uint8)
                      for i, n in enumerate(["f1.png", "f2.png", "f10.png"])}
            with mock.patch.dict(sys.modules, {"cv2": fake_cv2(images=images)}):
                src = ImageDirSource(d, fps=5.0)
                src.open()
                frames = _read_all(src)
            self.assertEqual([int(f.image[0, 0, 0]) for f in frames], [0, 1, 2])
            self.assertEqual([f.timestamp for f in frames], [0.0, 0.2, 0.4])

    def test_image_dir_errors(self):
        with self.assertRaises(FrameSourceError):
            ImageDirSource("/no/such/dir").open()
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FrameSourceError):
                ImageDirSource(d).open()

    def test_missing_cv2_gives_actionable_error(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.png").write_bytes(b"x")
            with mock.patch.dict(sys.modules, {"cv2": None}):   # forces ImportError
                with self.assertRaises(FrameSourceError) as cm:
                    ImageDirSource(d).open()
            self.assertIn("opencv", str(cm.exception).lower())


class TestOakFrameSource(unittest.TestCase):
    def _fake_module(self, fail=False):
        calls = {}

        class FakeCameraManager:
            def __init__(self, enable_stereo=None):
                calls["enable_stereo"] = enable_stereo
                self.n = 0

            def start(self):
                if fail:
                    raise RuntimeError("no device")
                calls["started"] = True

            def stop(self):
                calls["stopped"] = True

            def get_rgb_frame(self):
                self.n += 1
                return np.zeros((4, 4, 3), np.uint8)

        mod = types.ModuleType("camera.camera_manager")
        mod.CameraManager = FakeCameraManager
        return mod, calls

    def test_wiring_and_stereo_flag(self):
        mod, calls = self._fake_module()
        with mock.patch.dict(sys.modules, {"camera.camera_manager": mod}):
            src = OakFrameSource(enable_stereo=True)
            self.assertTrue(src.is_live)
            src.open()
            self.assertTrue(calls["enable_stereo"])
            self.assertIsNotNone(src.camera_manager)
            f = src.read()
            self.assertEqual(f.index, 0)
            self.assertIsNone(f.depth_mm)                # live frames carry no sim data
            src.close()
        self.assertTrue(calls["stopped"])

    def test_start_failure_is_a_clear_error(self):
        mod, _ = self._fake_module(fail=True)
        with mock.patch.dict(sys.modules, {"camera.camera_manager": mod}):
            with self.assertRaises(FrameSourceError) as cm:
                OakFrameSource().open()
        self.assertIn("failed to start", str(cm.exception))

    def test_missing_depthai_is_a_clear_error(self):
        with mock.patch.dict(sys.modules, {"camera.camera_manager": None}):
            with self.assertRaises(FrameSourceError) as cm:
                OakFrameSource().open()
        self.assertIn("DepthAI", str(cm.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
