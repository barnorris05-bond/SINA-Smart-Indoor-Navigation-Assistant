"""
tests/test_cli.py

CLI parsing/validation, offline end-to-end runs through main(), weights
resolution, provider factory, and the lazy-import guarantees that keep
mock/replay runs independent of DepthAI / OpenCV / PyTorch / pyttsx3.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from app.cli import CliError, build_parser, main, plan_run
from camera.device import OakFrameSource
from depth.provider_factory import build_provider
from simulation.scenarios import get_scenario, save_scenario
from vision.yolo_detector import PROJECT_ROOT, resolve_weights

REPO = Path(__file__).resolve().parent.parent


def plan(*argv):
    return plan_run(build_parser().parse_args(list(argv)))


def run_main(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TestPlanValidation(unittest.TestCase):
    def test_default_is_offline_synthetic_mock_with_truth_detector(self):
        p = plan()
        self.assertEqual((p.provider, p.source_kind, p.detector, p.mock_mode),
                         ("mock", "synthetic", "truth", "depthmap"))
        self.assertEqual(p.scenario.name, "mixed")          # never touches hardware
        self.assertEqual(p.audio_mode, "tts")

    def test_no_audio_selects_log_only(self):
        self.assertEqual(plan("--no-audio").audio_mode, "console")

    @staticmethod
    def plan_detector(onnx_path, ultralytics, *argv):
        """Plan a run with a deterministic auto-detector environment."""
        modules = {"ultralytics": mock.MagicMock() if ultralytics else None}
        with mock.patch("vision.onnx_detector.resolve_onnx_model",
                        return_value=onnx_path), \
                mock.patch.dict(sys.modules, modules):
            return plan(*argv)

    def test_video_and_image_dir_default_to_motion_without_explicit_model(self):
        for flag in ("--video", "--image-dir"):
            p = plan(flag, "x")
            self.assertEqual(p.detector, "motion")
            self.assertIsNone(p.mock_mode)

    def test_camera_with_mock_depth(self):
        p = self.plan_detector(
            "models/yolov8n.onnx", False, "--camera", "--weights", "models/yolov8n.onnx"
        )
        self.assertEqual((p.source_kind, p.provider, p.detector),
                         ("camera", "mock", "onnx"))

    def test_auto_detector_does_not_select_unverified_repository_weights(self):
        self.assertEqual(self.plan_detector(None, True, "--camera").detector, "motion")

    def test_auto_detector_falls_back_to_motion_without_onnx_or_ultralytics(self):
        self.assertEqual(self.plan_detector(None, False, "--camera").detector, "motion")

    def test_auto_detector_uses_an_explicit_local_yolo_model(self):
        with tempfile.TemporaryDirectory() as directory:
            weights = Path(directory) / "authorized.pt"
            weights.write_bytes(b"fixture")
            with mock.patch("app.cli.resolve_weights", return_value=str(weights)):
                p = self.plan_detector(
                    None, True, "--camera", "--weights", str(weights)
                )
        self.assertEqual(p.detector, "yolo")

    def test_auto_detector_rejects_missing_explicit_model(self):
        with mock.patch("app.cli.resolve_weights", return_value="missing.pt"):
            with self.assertRaisesRegex(CliError, "model not found locally"):
                plan("--camera", "--weights", "missing.pt")

    def test_motion_detector_is_accepted_for_live_sources(self):
        self.assertEqual(plan("--camera", "--detector", "motion").detector, "motion")

    def test_explicit_onnx_without_a_model_is_a_clean_cli_error(self):
        with mock.patch("vision.onnx_detector.resolve_onnx_model", return_value=None):
            with self.assertRaises(CliError):
                plan("--camera", "--detector", "onnx")

    def test_explicit_yolo_requires_weights(self):
        with self.assertRaisesRegex(CliError, "requires an explicit local --weights"):
            plan("--camera", "--detector", "yolo")

    def test_provider_oak_implies_camera(self):
        p = plan("--provider", "oak")
        self.assertEqual((p.source_kind, p.provider), ("camera", "oak"))

    def test_invalid_combinations(self):
        bad = [
            ["--provider", "oak", "--video", "v.mp4"],
            ["--provider", "oak", "--scenario", "mixed"],
            ["--provider", "oak", "--mock-mode", "bbox"],
            ["--video", "v.mp4", "--detector", "truth"],
            ["--video", "v.mp4", "--mock-mode", "depthmap"],
            ["--camera", "--loop"],
            ["--max-frames", "0"],
        ]
        for argv in bad:
            with self.assertRaises(CliError, msg=str(argv)):
                plan(*argv)

    def test_argparse_rejects_conflicting_flags(self):
        for argv in (["--headless", "--visualize"],
                     ["--video", "a", "--image-dir", "b"],
                     ["--scenario", "mixed", "--replay", "x.json"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                build_parser().parse_args(argv)
            self.assertEqual(cm.exception.code, 2)


class TestMain(unittest.TestCase):
    def test_list_scenarios(self):
        code, out, _ = run_main("--list-scenarios")
        self.assertEqual(code, 0)
        self.assertIn("approaching_person", out)

    def test_headless_offline_run_end_to_end(self):
        code, out, _ = run_main("--scenario", "approaching_person",
                                "--headless", "--no-audio")
        self.assertEqual(code, 0)
        self.assertIn("SIMULATED", out)
        self.assertIn("STOP", out)
        self.assertIn("Run summary: 90 frames", out)
        self.assertIn("distance provenance: SIMULATED=90", out)

    def test_max_frames_and_quiet(self):
        code, out, _ = run_main("--headless", "--no-audio", "--max-frames", "5", "--quiet")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "")

    def test_replay_json_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "scene.json"
            save_scenario(get_scenario("crossing_chair"), p)
            code, out, _ = run_main("--replay", str(p), "--headless", "--no-audio")
        self.assertEqual(code, 0)
        self.assertIn("Run summary: 75 frames", out)

    def test_replay_bad_file_is_a_clean_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            p.write_text(json.dumps({"num_frames": 5, "tracks": [{"label": "x"}]}))
            code, _, err = run_main("--replay", str(p), "--headless", "--no-audio")
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("error:"))
        self.assertNotIn("Traceback", err)

    def test_unknown_scenario_and_missing_inputs_exit_2(self):
        for argv in (["--scenario", "nope"], ["--video", "/no/file.mp4"],
                     ["--image-dir", "/no/dir"], ["--replay", "/no/x.json"]):
            code, _, err = run_main(*argv, "--headless", "--no-audio")
            self.assertEqual(code, 2, msg=str(argv))
            self.assertIn("error:", err)

    def test_window_without_opencv_is_a_clean_error(self):
        with mock.patch.dict(sys.modules, {"cv2": None}):
            code, _, err = run_main("--no-audio", "--max-frames", "2")
        self.assertEqual(code, 2)
        self.assertIn("--headless", err)

    def test_oak_without_depthai_fails_cleanly_not_with_black_frames(self):
        with mock.patch.dict(sys.modules, {"camera.camera_manager": None}):
            code, _, err = run_main("--provider", "oak", "--headless", "--no-audio")
        self.assertEqual(code, 2)
        self.assertIn("DepthAI", err)

    def test_yolo_without_ultralytics_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(sys.modules, {"ultralytics": None, "cv2": None}):
            code, _, err = run_main("--image-dir", d, "--detector", "yolo",
                                    "--headless", "--no-audio")
        self.assertEqual(code, 2)          # empty dir / no cv2 -> source error first
        self.assertIn("error:", err)


class TestProviderFactory(unittest.TestCase):
    def test_mock_modes(self):
        self.assertEqual(build_provider("mock", mock_mode="scenario").name, "mock_scenario")
        self.assertEqual(build_provider("mock", mock_mode="bbox").name, "mock_bbox")
        self.assertEqual(build_provider("mock", mock_mode="depthmap").name,
                         "synthetic_depthmap")
        self.assertTrue(build_provider("mock").name)       # config default

    def test_errors(self):
        for kw in ({"kind": "nope"}, {"kind": "oak"}, {"kind": "mock", "mock_mode": "x"}):
            with self.assertRaises(ValueError, msg=str(kw)):
                build_provider(**kw)

    def test_oak_provider_is_measured_and_built_from_camera_manager(self):
        class FakeCam:
            def get_depth_frame(self): return None
            def get_depth_health(self): return {}
            def is_depth_available(self): return False
        p = build_provider("oak", camera_manager=FakeCam())
        self.assertEqual(p.name, "oak_stereo")
        self.assertEqual(p.PROVENANCE.value, "MEASURED")


class TestWeightsResolution(unittest.TestCase):
    def test_default_resolves_against_project_root_not_cwd(self):
        """Holds whether or not the weights file is present (CI ships none)."""
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                got = resolve_weights("yolo11n.pt")
            finally:
                os.chdir(old)
        self.assertEqual(Path(got), (PROJECT_ROOT / "yolo11n.pt").resolve())

    def test_absolute_and_models_dir_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d) / "custom.pt"
            w.write_bytes(b"x")
            self.assertEqual(resolve_weights(str(w)), str(w))
        models = PROJECT_ROOT / "models"
        probe = models / "_probe_weights.pt"
        probe.write_bytes(b"x")
        try:
            self.assertEqual(Path(resolve_weights("_probe_weights.pt")), probe.resolve())
        finally:
            probe.unlink()
        # A missing relative name is still anchored at the project root, never
        # at the cwd - see test_missing_weights_never_resolve_against_cwd.
        self.assertEqual(Path(resolve_weights("missing_model.pt")),
                         PROJECT_ROOT / "missing_model.pt")

    def test_missing_weights_never_resolve_against_cwd(self):
        """A checkout without weights (CI) must behave like a developer tree."""
        name = "definitely-absent-weights.pt"
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                got = resolve_weights(name)
                default = resolve_weights()
            finally:
                os.chdir(old)
        self.assertTrue(Path(got).is_absolute(), got)
        self.assertEqual(Path(got), PROJECT_ROOT / name)
        self.assertEqual(Path(default), PROJECT_ROOT / "yolo11n.pt")
        self.assertNotIn(d, str(got))

    def test_yolo_missing_weights_fail_without_automatic_download(self):
        from vision.yolo_detector import YOLODetector
        with self.assertRaisesRegex(RuntimeError, "automatic model downloads are disabled"):
            YOLODetector("missing-authorized-model.pt").load_model()

    def test_cli_default_weights_flag(self):
        self.assertIsNone(build_parser().parse_args([]).weights)
        self.assertEqual(build_parser().parse_args(["--weights", "a.pt"]).weights, "a.pt")


class TestLazyImports(unittest.TestCase):
    """Run in a fresh interpreter so other tests cannot mask an import."""

    def test_offline_run_imports_no_heavy_or_hardware_modules(self):
        code = textwrap.dedent("""
            import sys, io, contextlib
            from app.cli import main
            with contextlib.redirect_stdout(io.StringIO()):
                rc = main(["--scenario", "mixed", "--headless", "--no-audio", "--quiet"])
            bad = [m for m in ("depthai", "cv2", "ultralytics", "torch", "pyttsx3")
                   if m in sys.modules]
            print("RC", rc, "BAD", bad)
        """)
        proc = subprocess.run([sys.executable, "-c", code], cwd=REPO,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("RC 0 BAD []", proc.stdout)

    def test_importing_main_and_frame_sources_is_dependency_free(self):
        code = ("import sys, main, camera.device, vision.yolo_detector, "
                "depth.provider_factory\n"
                "print([m for m in ('depthai','cv2','ultralytics','torch') if m in sys.modules])")
        proc = subprocess.run([sys.executable, "-c", code], cwd=REPO,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.stdout.strip(), "[]", proc.stderr)


class RunBannerDepthProvenanceTest(unittest.TestCase):
    """The startup banner must never overstate what the depth numbers are."""

    class _Source:
        name = "webcam:0"

    class _Detector:
        pass

    @staticmethod
    def _plan(provider: str):
        from app.cli import RunPlan
        return RunPlan(provider=provider, source_kind="camera", detector="motion",
                       mock_mode=None, audio_mode="console", headless=True)

    def test_mock_is_labelled_simulated(self):
        from app.cli import _banner
        class _Provider:
            name = "mock"
        text = _banner(self._plan("mock"), self._Source(), self._Detector(),
                       _Provider(), "console")
        self.assertIn("SIMULATED", text)
        self.assertNotIn("MEASURED", text)

    def test_monocular_is_estimated_not_measured(self):
        from app.cli import _banner
        class _Provider:
            name = "monocular"
        text = _banner(self._plan("monocular"), self._Source(), self._Detector(),
                       _Provider(), "console")
        self.assertIn("ESTIMATED", text)
        self.assertNotIn("MEASURED", text)

    def test_oak_without_depth_is_reported_unavailable(self):
        from app.cli import _banner
        class _Camera:
            depth_status = "DEPTH_DISABLED"
            @staticmethod
            def is_depth_available():
                return False
        class _Provider:
            name = "oak_stereo"
            _camera = _Camera()
        text = _banner(self._plan("oak"), self._Source(), self._Detector(),
                       _Provider(), "console")
        self.assertIn("DEPTH UNAVAILABLE", text)
        self.assertNotIn("MEASURED", text)

    def test_oak_with_flowing_depth_is_measured(self):
        from app.cli import _banner
        class _Camera:
            depth_status = "DEPTH_OK"
            @staticmethod
            def is_depth_available():
                return True
        class _Provider:
            name = "oak_stereo"
            _camera = _Camera()
        text = _banner(self._plan("oak"), self._Source(), self._Detector(),
                       _Provider(), "console")
        self.assertIn("MEASURED", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
