"""
app/cli.py

Command-line front end for SINA. Hardware is NEVER touched unless asked
for explicitly (--camera or --provider oak); the default run is a fully
offline synthetic scenario with the mock depth stack.

Examples
    python main.py --headless --no-audio                    # offline smoke run
    python main.py --scenario approaching_person            # window + speech
    python main.py --video corridor.mp4 --weights yolo11n.pt
    python main.py --image-dir frames/ --headless --no-audio
    python main.py --replay my_scene.json --headless
    python main.py --camera                                 # live OAK RGB, mock depth
    python main.py --provider oak                           # live OAK RGB + stereo depth

Exit codes: 0 success, 2 usage/input/startup error.
"""

import argparse
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from app.display import (Display, ImageExportDisplay, NullDisplay)
from app.pipeline import FrameClock, SinaPipeline
from app.runner import ChangeReporter, run_loop
from audio.audio_manager import build_audio_manager
from camera.device import (CameraSubsystemSource, FrameSource,
                           FrameSourceError, ImageDirSource,
                           OakFrameSource, VideoFileSource)
from depth.provider_factory import MOCK_MODES, PROVIDER_KINDS, build_provider
from simulation.scenarios import (DEFAULT_SCENARIO, Scenario, ScenarioError,
                                  get_scenario, load_scenario, scenario_names)
from simulation.source import SyntheticSource
from simulation.stubs import NullDetector, TruthDetector
from vision.object_detector import ObjectDetector
from vision.yolo_detector import YOLODetector, resolve_weights


class CliError(Exception):
    """User-facing usage error (printed as one line, exit code 2)."""


@dataclass
class RunPlan:
    provider: str
    source_kind: str            # synthetic | video | images | camera
    detector: str               # yolo | truth | none
    mock_mode: Optional[str]    # None -> config default
    audio_mode: str             # tts | console
    headless: bool
    scenario: Optional[Scenario] = None
    path: Optional[str] = None
    export_dir: Optional[str] = None
    record_path: Optional[str] = None
    telemetry_port: int = 0      # 0 = notch-HUD telemetry off
    telemetry_host: str = "127.0.0.1"
    telemetry_token: Optional[str] = None
    ipc_port: int = 8766         # camera IPC bridge port (0 = off)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="main.py",
        description="SINA - Smart Indoor Navigation Assistant. Runs offline "
                    "(synthetic/recorded input + mock depth) by default; live "
                    "OAK-D hardware only with --camera or --provider oak.",
    )
    p.add_argument("--provider", choices=PROVIDER_KINDS, default="mock",
                   help="depth provider: mock = SIMULATED distances (default); "
                        "oak = MEASURED OAK-D stereo (needs USB 3.x)")
    src = p.add_argument_group("input source (pick one; default: --scenario %s)"
                               % DEFAULT_SCENARIO)
    g = src.add_mutually_exclusive_group()
    g.add_argument("--scenario", metavar="NAME",
                   help="built-in synthetic scenario (see --list-scenarios)")
    g.add_argument("--replay", metavar="FILE.json",
                   help="synthetic scenario defined in a JSON file")
    g.add_argument("--video", metavar="PATH", help="video file (needs OpenCV)")
    g.add_argument("--image-dir", metavar="DIR",
                   help="directory of images, natural filename order (needs OpenCV)")
    g.add_argument("--camera", action="store_true",
                   help="live OAK-D RGB (implied by --provider oak)")
    g.add_argument("--webcam", metavar="INDEX_OR_URL", default=None,
                   help="live USB webcam index (e.g. 0) or IP camera stream URL (needs OpenCV)")
    p.add_argument("--list-scenarios", action="store_true",
                   help="list built-in scenarios and exit")
    p.add_argument("--loop", action="store_true",
                   help="restart finite sources at the end (use --max-frames to stop)")
    p.add_argument("--max-frames", type=int, metavar="N", default=None,
                   help="stop after N frames")

    d = p.add_argument_group("detection / depth")
    d.add_argument("--detector", choices=("auto", "onnx", "yolo", "motion", "truth", "none"),
                   default="auto",
                   help="auto = truth for synthetic, onnx/yolo/motion for live; "
                        "explicit: onnx, yolo, motion, truth, none")
    d.add_argument("--weights", metavar="PATH", default=None,
                   help="explicit local model weights; relative paths resolve "
                        "against the project root (no model is selected by default)")
    d.add_argument("--mock-mode", choices=("auto",) + MOCK_MODES, default="auto",
                   help="mock depth strategy; auto = depthmap for synthetic input, "
                        "config/mock_depth.py default otherwise")

    o = p.add_argument_group("output")
    w = o.add_mutually_exclusive_group()
    w.add_argument("--headless", action="store_true",
                   help="no window; print decision changes and a run summary")
    w.add_argument("--visualize", action="store_true",
                   help="show the live window (default unless --headless)")
    o.add_argument("--record", metavar="PATH.jsonl", default=None,
                   help="write measurement records to PATH.jsonl and the "
                        "frame trace to PATH.events.jsonl")
    o.add_argument("--export-dir", metavar="DIR", default=None,
                   help="write HUD-rendered frames to DIR as PNGs "
                        "(works with --headless; needs OpenCV)")
    o.add_argument("--telemetry-port", type=int, metavar="PORT", default=0,
                   help="serve the live notch HUD (frontend/) on "
                        "http://127.0.0.1:PORT; 0 = off "
                        "(works with all input sources)")
    o.add_argument("--telemetry-host", default="127.0.0.1", metavar="HOST",
                   help="host to bind the telemetry bridge to (default: 127.0.0.1)")
    o.add_argument("--telemetry-token", default=None, metavar="TOKEN",
                   help="bearer token required for telemetry stream and controls "
                        "(or set SINA_BRIDGE_TOKEN env var)")
    o.add_argument("--ipc-port", type=int, metavar="PORT", default=8766,
                   help="camera IPC bridge for the HUD on http://127.0.0.1:PORT "
                        "(default 8766; 0 = off; only started for a live camera)")
    o.add_argument("--no-audio", action="store_true",
                   help="log-only announcements (no speech engine needed)")
    o.add_argument("--quiet", action="store_true", help="suppress banner and reports")
    # Internal: the Electron supervisor passes its own PID so the engine can
    # exit if it is orphaned (otherwise a killed app leaves Python holding
    # the camera). Hidden because it is not a user-facing control.
    o.add_argument("--parent-pid", type=int, default=0, help=argparse.SUPPRESS)
    return p


# ----------------------------------------------------------
# Validation (pure: no hardware, no I/O)
# ----------------------------------------------------------

def plan_run(args: argparse.Namespace) -> RunPlan:
    if args.max_frames is not None and args.max_frames <= 0:
        raise CliError("--max-frames must be a positive integer")
    if args.telemetry_port and not 0 < args.telemetry_port <= 65535:
        raise CliError("--telemetry-port must be between 1 and 65535 (0 = off)")
    ipc_port = getattr(args, "ipc_port", 8766)
    if ipc_port and not 0 < ipc_port <= 65535:
        raise CliError("--ipc-port must be between 1 and 65535 (0 = off)")
    telemetry_host = getattr(args, "telemetry_host", "127.0.0.1")
    telemetry_token = getattr(args, "telemetry_token", None)
    if args.telemetry_port and telemetry_host not in ("127.0.0.1", "localhost", "::1", "[::1]"):
        import os
        token = telemetry_token or os.environ.get("SINA_BRIDGE_TOKEN")
        if not token:
            raise CliError("--telemetry-token (or SINA_BRIDGE_TOKEN) is mandatory when --telemetry-host is non-loopback")

    scenario = None
    path = None
    webcam_arg = getattr(args, "webcam", None)
    if webcam_arg is not None:
        kind = "webcam"
        # Parse numeric strings like "0" into int
        try:
            path = int(webcam_arg)
        except ValueError:
            path = str(webcam_arg)
    elif args.camera or (args.provider == "oak" and not (
            args.scenario or args.replay or args.video or args.image_dir)):
        kind = "camera"
    elif args.video:
        kind, path = "video", args.video
    elif args.image_dir:
        kind, path = "images", args.image_dir
    elif args.replay:
        kind, scenario = "synthetic", load_scenario(args.replay)
    else:
        kind, scenario = "synthetic", get_scenario(args.scenario or DEFAULT_SCENARIO)

    if args.provider == "oak" and kind != "camera":
        raise CliError("--provider oak needs the live camera; it cannot be combined "
                       "with --scenario/--replay/--video/--image-dir/--webcam")
    if args.loop and kind in ("camera", "webcam"):
        raise CliError("--loop does not apply to live camera / webcam sources")

    detector = args.detector
    if detector == "auto":
        if kind == "synthetic":
            detector = "truth"
        elif args.weights:
            if args.weights.casefold().endswith(".onnx"):
                from vision.onnx_detector import resolve_onnx_model
                if not resolve_onnx_model(args.weights):
                    raise CliError(
                        f"--weights model not found: {args.weights}"
                    )
                detector = "onnx"
            else:
                resolved_weights = resolve_weights(args.weights)
                if not Path(resolved_weights).is_file():
                    raise CliError(
                        f"--weights model not found locally: {args.weights}"
                    )
                try:
                    import ultralytics  # noqa: F401
                except ImportError as error:
                    raise CliError(
                        "--weights selects a YOLO model, but Ultralytics is not "
                        "installed (pip install ultralytics)"
                    ) from error
                detector = "yolo"
        else:
            # Do not implicitly run a repository-local checkpoint whose
            # provenance/license has not been verified by the operator.
            detector = "motion"
    if detector == "truth" and kind != "synthetic":
        raise CliError("--detector truth only works with synthetic input "
                       "(--scenario/--replay); use --detector auto, onnx or yolo")
    if detector == "onnx":
        # Fail at plan time with a one-line message instead of starting the
        # engine and crashing on the first frame (the supervisor would report
        # a healthy bridge for a detector that can never run).
        from vision.onnx_detector import resolve_onnx_model
        onnx_path = resolve_onnx_model(
            args.weights if args.weights and args.weights.casefold().endswith(".onnx")
            else None
        )
        if not onnx_path:
            raise CliError("--detector onnx needs an ONNX model file; put one in models/ "
                           "(e.g. models/yolov8n.onnx) or pass --weights path/to/model.onnx")

    if detector == "yolo":
        if not args.weights:
            raise CliError(
                "--detector yolo requires an explicit local --weights path; "
                "verify the model's authorization before use"
            )
        if not Path(resolve_weights(args.weights)).is_file():
            raise CliError(f"YOLO model file not found locally: {args.weights}")

    mock_mode = None if args.mock_mode == "auto" else args.mock_mode
    if args.provider == "oak" and mock_mode is not None:
        raise CliError("--mock-mode cannot be used with --provider oak")
    if args.mock_mode == "auto" and kind == "synthetic":
        mock_mode = "depthmap"
    if mock_mode == "depthmap" and kind != "synthetic":
        raise CliError("--mock-mode depthmap needs synthetic input "
                       "(use scenario or bbox for video/images/camera)")

    return RunPlan(
        provider=args.provider, source_kind=kind, detector=detector,
        mock_mode=mock_mode, audio_mode="console" if args.no_audio else "tts",
        headless=args.headless, scenario=scenario, path=path,
        export_dir=args.export_dir,
        record_path=args.record,
        telemetry_port=args.telemetry_port,
        telemetry_host=telemetry_host,
        telemetry_token=telemetry_token,
        ipc_port=ipc_port,
    )


# ----------------------------------------------------------
# Assembly
# ----------------------------------------------------------

def make_source(plan: RunPlan, loop: bool) -> FrameSource:
    if plan.source_kind == "synthetic":
        return SyntheticSource(plan.scenario, loop=loop)
    if plan.source_kind == "video":
        return VideoFileSource(plan.path, loop=loop)
    if plan.source_kind == "images":
        return ImageDirSource(plan.path, loop=loop)
    if plan.source_kind == "webcam":
        if isinstance(plan.path, int):
            # Device index: unified camera subsystem (USB backend).
            from config.camera import CameraMode
            return CameraSubsystemSource(
                mode=CameraMode.USB_ONLY, device_index=plan.path, strict=False)
        # A network/IP stream has no local device: keep the URL source.
        from camera.webcam import WebcamFrameSource
        return WebcamFrameSource(source=plan.path)
    if plan.provider == "oak":
        # Explicit OAK stereo request: unchanged hardware path.
        return OakFrameSource(enable_stereo=True)
    from config.camera import CameraMode
    return CameraSubsystemSource(mode=CameraMode.AUTO, strict=False)


def make_detector(plan: RunPlan, weights: Optional[str]) -> ObjectDetector:
    if plan.detector == "truth":
        return TruthDetector()
    if plan.detector == "none":
        return NullDetector()
    if plan.detector == "motion":
        from vision.motion_detector import MotionObstacleDetector
        return MotionObstacleDetector()
    if plan.detector == "onnx":
        from vision.onnx_detector import ONNXDetector
        model_path = weights if weights and weights.casefold().endswith(".onnx") else None
        return ONNXDetector(model_path=model_path)
    if not weights:
        raise CliError("--detector yolo requires an explicit local --weights path")
    return YOLODetector(weights)


def _depth_note(plan: RunPlan, provider) -> str:
    """Describe what the depth numbers actually are, never more than that."""
    if getattr(provider, "name", "") == "null_depth":
        return " (RGB-ONLY camera: no depth measurement)"
    if plan.provider == "mock":
        return " (SIMULATED distances - not real measurements)"
    if plan.provider == "monocular":
        return " (ESTIMATED distances - monocular model, not measured)"
    camera = getattr(provider, "_camera", None)
    available = getattr(camera, "is_depth_available", None)
    if callable(available) and not available():
        status = getattr(camera, "depth_status", "UNAVAILABLE")
        return f" (stereo DEPTH UNAVAILABLE: {status} - no depth measurement)"
    return " (MEASURED stereo)"


def _banner(plan: RunPlan, source: FrameSource, detector: ObjectDetector,
            provider, audio_mode: str) -> str:
    sim = _depth_note(plan, provider)
    return (f"SINA | source={source.name} | detector={type(detector).__name__} | "
            f"depth={provider.name}{sim} | audio={audio_mode} | "
            f"{'headless' if plan.headless else 'window (q/Esc quits)'}")


def _build_source_provider(plan: RunPlan, source, subsystem, clock):
    """Depth provider matched to the camera that is actually running."""
    backend = getattr(subsystem, "active_backend", None)
    if backend == "usb":
        # A USB webcam has no metric depth. NullDepthProvider reports
        # UNAVAILABLE, so nothing fabricated can reach navigation.
        from depth.null_provider import NullDepthProvider
        return NullDepthProvider()
    return build_provider(
        plan.provider,
        camera_manager=getattr(source, "camera_manager", None),
        mock_mode=plan.mock_mode, clock=clock)


def execute(args: argparse.Namespace, plan: RunPlan) -> int:
    source = make_source(plan, args.loop)
    clock = time.time if source.is_live else FrameClock()
    display: Display = NullDisplay()
    pipeline: Optional[SinaPipeline] = None
    recorder = None
    publisher = None
    bridge = None
    started = False

    source.open()
    if getattr(args, "parent_pid", 0):
        from utils.parent_watchdog import start_parent_watchdog
        start_parent_watchdog(args.parent_pid, on_parent_exit=source.close)
    try:
        subsystem = getattr(source, "camera_subsystem", None)
        provider = _build_source_provider(plan, source, subsystem, clock)
        detector = make_detector(plan, args.weights)
        # Only the mock provider invents distances; say so when it is used
        # with a live camera, and never speak those numbers as measured.
        simulated_depth = (
            source.is_live
            and getattr(provider, "name", "").startswith("mock"))
        if simulated_depth:
            # A webcam cannot supply metric depth: the mock table invents
            # distances from (label, region). Say so loudly instead of
            # letting a STOP/CRITICAL look like a measurement.
            from utils.logger import logger
            logger.warning(
                "Depth | live source with the mock provider: distances are "
                "SIMULATED placeholders, not measurements"
            )
            if not args.quiet:
                print("WARNING: live camera + mock depth -> distances are "
                      "SIMULATED, not measured (development mode).")
        audio = build_audio_manager(plan.audio_mode, clock=clock)
        if simulated_depth:
            # Never speak a fabricated distance as though it were measured.
            audio.set_simulated_distance_speech(False)
        if plan.record_path:
            from app.recording import open_session
            recorder = open_session(plan.record_path, source.name)
        pipeline = SinaPipeline(detector, provider, audio, clock=clock,
                                recorder=recorder)

        if not plan.headless:
            from app.display import OpenCvDisplay
            try:
                display = OpenCvDisplay()
            except RuntimeError as error:
                raise CliError(str(error)) from error
        elif plan.export_dir:
            try:
                display = ImageExportDisplay(plan.export_dir)
            except RuntimeError as error:
                raise CliError(str(error)) from error

        # Run-level facts the per-frame HUD cannot infer by itself.
        from app.display import HudContext
        display.configure(HudContext(
            provider_name=plan.provider,
            source_name=source.name,
            nominal_fps=source.fps,
            provider=provider,
            audio=audio,
        ))

        try:
            pipeline.start()
            started = True
        except RuntimeError as error:
            raise CliError(str(error)) from error

        # Optional notch-HUD telemetry: loopback only, never on unless asked.
        if plan.telemetry_port:
            from app.telemetry import TelemetryPublisher
            if plan.source_kind == 'synthetic':
                _tp_scenario = plan.scenario.name
                _tp_source_label = None
            else:
                from app.telemetry_bridge import EXTERNAL_SOURCE_LABEL
                _tp_scenario = EXTERNAL_SOURCE_LABEL
                _tp_source_label = source.name
            publisher = TelemetryPublisher(
                scenario=_tp_scenario,
                source_label=_tp_source_label,
                depth_provider=plan.provider,
                provider=provider,
                detector=detector,
                audio=audio,
                source=source,
                port=plan.telemetry_port,
                host=plan.telemetry_host,
                token=plan.telemetry_token,
            )
            publisher.start()

        # Camera IPC bridge: loopback only. It also runs without a camera
        # subsystem, where it reports SIMULATED, so the HUD can distinguish
        # "no camera in this run" from "the engine is not reporting".
        if plan.ipc_port:
            from ipc.bridge import CameraBridge
            bridge = CameraBridge(subsystem, port=plan.ipc_port)
            bridge.start()
            if not bridge.wait_ready(timeout=3.0):
                print("warning: " + (bridge.startup_error or "camera bridge failed"),
                      file=sys.stderr)
                print("warning: the HUD camera panel will report the bridge as "
                      "offline; camera capture itself is unaffected.",
                      file=sys.stderr)
                bridge.stop()
                bridge = None

        if not args.quiet:
            print(_banner(plan, source, detector, provider, plan.audio_mode))
            if bridge is not None:
                print(f"camera ipc: {bridge.url}/status")
            if publisher is not None:
                print(f"telemetry: {publisher.url} | notch HUD: "
                      f"cd frontend && npm run electron:dev")
        reporter = ChangeReporter() if (plan.headless and not args.quiet) else None

        def observe(result) -> None:
            """Per processed frame: publish telemetry, then report."""
            if publisher is not None:
                publisher.publish(result)
            if reporter is not None:
                reporter(result)

        hook = observe if (publisher is not None or reporter is not None) else None
        try:
            stats = run_loop(source, pipeline, display=display,
                             max_frames=args.max_frames, reporter=hook,
                             pace=not plan.headless)
        except KeyboardInterrupt:
            print("Interrupted.")
            return 0
        if not args.quiet:
            print(stats.format())
            if recorder is not None:
                print(recorder.summary())
        return 0
    finally:
        if bridge is not None:
            bridge.stop()
        if publisher is not None:
            publisher.stop()
        if started and pipeline is not None:
            pipeline.stop()
        if recorder is not None:
            recorder.close()
        display.close()
        source.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.list_scenarios:
        for name in scenario_names():
            print(f"{name:20s} {get_scenario(name).description}")
        return 0
    try:
        return execute(args, plan_run(args))
    except (CliError, FrameSourceError, ScenarioError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
