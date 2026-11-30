# SINA — Smart Indoor Navigation Assistant

An offline-first indoor navigation aid for blind and low-vision users. SINA
watches a camera feed, fuses object detections with depth, decides what the
user should do over time, and speaks it — while showing an operator exactly
how confident that decision is and where its numbers came from.

> **Status: software complete, hardware validation pending.**
> Sprints A–D are implemented and covered by the offline suite. The OAK-D
> path (`--provider oak`) is written and refuses to pretend otherwise, but
> it has **not** been validated on a device: no USB 3.x port/cable was
> available during development. See [Hardware deployment](#hardware-deployment-oak-d).

---

## Quick Start

The fastest way to run SINA with the floating notch HUD in one command:

```powershell
# Windows PowerShell — starts SINA + Electron notch together
python run_sina_notch.py
```

```bash
# bash / zsh
python run_sina_notch.py
```

This starts SINA with telemetry on port 8765, waits 1.5 s for the bridge to come up,
then opens the Electron notch window. Press Ctrl+C to shut down both.

Options: `--scenario NAME`, `--port PORT`, `--no-audio`, `--headless`.
Any extra flags are forwarded to SINA (e.g. `--max-frames 60`).

For manual step-by-step setup, see [commands.txt](commands.txt).

---

## Why this design

Two rules shape the whole codebase:

1. **Never fake a measurement.** Every distance carries a provenance badge —
   `MEASURED`, `SIMULATED`, `UNAVAILABLE` or `STALE`. Mock values are labelled
   as simulated in the logs, the HUD and the JSONL records. A stale reading is
   never reused silently, and "unknown" is never treated as "safe".
2. **Run without hardware, without ML, without a display.** The default run is
   a deterministic synthetic scenario through the real decision pipeline. No
   `depthai`, no `ultralytics`, no `torch`, no PyPI wheels beyond NumPy and
   OpenCV.

That is what makes the interesting parts — risk hysteresis, temporal
stabilization, announcement gating — testable on any laptop.

---

## Architecture

```text
                 +-------------------+        +--------------------+
   input         |  FrameSource      |        |  DepthProvider     |
                 |  OakFrameSource   |        |  OakStereoDepth    |
                 |  VideoFileSource  |        |  ScenarioDepth     |
                 |  ImageDirSource   |        |  BboxSynthetic     |
                 |  SyntheticSource  |        |  SyntheticDepthmap |
                 +---------+---------+        +----------+---------+
                           |                             |
                           v                             v
   perception   +-----------------------------------------------+
                | ObjectDetector -> DetectionManager            |
                |   -> ObjectTracker -> DistanceFusion          |
                |   -> MotionEstimator -> RiskEstimator         |
                +-----------------------+-----------------------+
                                        |
                                        v
   decision     +-----------------------------------------------+
                | DistanceNavigator -> TemporalNavigator        |
                |   (hysteresis, de-escalation persistence,     |
                |    critical override)                         |
                +-----------------------+-----------------------+
                                        |
                        +---------------+---------------+
                        v                               v
   output       +-----------------+             +-----------------+
                | AudioManager    |             | HUD (gui/)      |
                | Announcer gate  |             | pure renderer   |
                | Speaker thread  |             | + window/export |
                +-----------------+             +-----------------+
                                        |
                                        v
   offline      +-----------------------------------------------+
                | evaluation/  records -> analyze -> replay     |
                +-----------------------------------------------+
```

```mermaid
graph LR
    subgraph Input
        FS[FrameSource<br/>oak / video / images / synthetic]
        DP[DepthProvider<br/>oak stereo / mock / synthetic map]
    end
    subgraph Perception
        OD[ObjectDetector] --> DM[DetectionManager] --> OT[ObjectTracker]
        OT --> DF[DistanceFusion]
        DF --> ME[MotionEstimator] --> RE[RiskEstimator]
    end
    subgraph Decision
        DN[DistanceNavigator] --> TN[TemporalNavigator]
    end
    subgraph Output
        AM[AudioManager / Announcer]
        HUD[gui render_hud]
    end
    subgraph Offline
        REC[MeasurementRecorder] --> ANA[evaluation analyze]
        REC --> REP[evaluation replay]
    end
    FS --> OD
    DP --> DF
    RE --> TN
    TN --> AM
    TN --> HUD
    TN --> REC
```

### Stage responsibilities

| Stage | Module | Owns |
|---|---|---|
| Frame source | `camera/device.py`, `simulation/source.py` | where pixels come from |
| Depth | `depth/` | distance + provenance, nothing else |
| Tracking | `vision/object_tracker.py` | identity (`track_id`) |
| Fusion | `vision/distance_fusion.py` | the one place a distance is attached |
| Motion | `vision/motion_estimator.py` | approaching / receding, closing rate |
| Risk | `navigation/risk_estimator.py` | **sole** risk classifier (LOW…CRITICAL) |
| Navigation | `navigation/distance_navigator.py` | distance-band candidate action |
| Stabilization | `navigation/temporal_navigator.py` | what is *displayed* over time |
| Speech | `audio/` | whether/when to speak |
| HUD | `gui/` | pure rendering, no side effects |
| Evaluation | `evaluation/` | records, metrics, replay |

---

## Quickstart (offline, no OAK-D, no USB 3.0)

```powershell
# Windows PowerShell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python main.py --headless --no-audio            # 1) offline smoke run
python main.py --visualize                      # 2) live HUD window
```

```bash
# bash / zsh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python main.py --headless --no-audio
python main.py --visualize
```

The default run is the `mixed` scenario at 15 fps with the mock depth stack
and log-only announcements. **No hardware is touched** unless you pass
`--camera` or `--provider oak`.

### Built-in synthetic scenarios

| Scenario | Frames | What it exercises | Golden behaviour |
|---|---|---|---|
| `approaching_person` | 90 | center-lane escalation | CONTINUE → SLOW_DOWN → STOP |
| `corridor_clear` | 60 | the quiet case | CONTINUE only |
| `crossing_chair` | 75 | lateral hazard | MOVE_RIGHT → SLOW_DOWN → MOVE_LEFT |
| `mixed` | 120 | everything, incl. de-escalation | … → STOP → CONTINUE |
| `static_hazards` | 45 | steady side obstacle | MOVE_RIGHT |

```bash
python main.py --list-scenarios
python main.py --scenario approaching_person --visualize
python main.py --scenario crossing_chair --headless --no-audio --max-frames 30
```

### Recorded video / image folders

```bash
python main.py --video corridor.mp4 --weights yolo11n.pt     # needs requirements-oak.txt
python main.py --image-dir frames/ --headless --no-audio
```

These paths use the YOLO detector, so they need `ultralytics` (and therefore
PyTorch). The synthetic path never does.

---

## CLI reference

`python main.py --help` shows the same table.

| Flag | Values | Default | Meaning |
|---|---|---|---|
| `--provider` | `mock`, `oak` | `mock` | depth source. `mock` = **SIMULATED**; `oak` = **MEASURED** stereo (needs USB 3.x) |
| `--scenario` | `NAME` | `mixed` | built-in synthetic scenario |
| `--replay` | `FILE.json` | — | synthetic scenario loaded from JSON |
| `--video` | `PATH` | — | video file input (lazy OpenCV) |
| `--image-dir` | `DIR` | — | directory of images, natural filename order |
| `--camera` | flag | off | live OAK-D RGB only; depth still from `--provider` |
| `--list-scenarios` | flag | — | print scenarios and exit |
| `--detector` | `auto`, `yolo`, `truth`, `none` | `auto` | `auto` = `truth` for synthetic input, `yolo` otherwise |
| `--weights` | `PATH` | `yolo11n.pt` | YOLO weights, resolved against the project root first |
| `--mock-mode` | `auto`, `scenario`, `bbox`, `depthmap` | `auto` | mock depth strategy; `auto` = `depthmap` for scenarios |
| `--loop` | flag | off | restart finite sources (combine with `--max-frames`) |
| `--max-frames` | `N` | — | stop after N frames |
| `--headless` | flag | off | no window; prints decision changes + summary |
| `--visualize` | flag | on unless headless | live HUD window (`q` / `Esc` quits) |
| `--export-dir` | `DIR` | — | write HUD-rendered PNGs (`frame_000000.png`, …) |
| `--record` | `PATH.jsonl` | — | write measurement records + `PATH.events.jsonl` trace |
| `--no-audio` | flag | off | log-only announcements (no speech engine) |
| `--quiet` | flag | off | suppress banner and reports |

Exit codes: `0` success, `2` usage/input/startup error (one line, no traceback).

`--headless` and `--visualize` are mutually exclusive, as are the input
flags (`--scenario` / `--replay` / `--video` / `--image-dir` / `--camera`).

---

## Detector selection (0.3.0)

`--detector auto` resolves at plan time, never at the first frame:

| Input | `auto` chooses |
|---|---|
| synthetic (`--scenario`, `--replay`) | `truth` (ground-truth stand-in) |
| webcam / video / images / OAK-D | `onnx` if an ONNX model resolves, else `yolo` if `ultralytics` imports, else `motion` |

Explicit values: `--detector onnx | yolo | motion | truth | none`.

- **onnx** runs YOLOv8 / YOLO11 models through OpenCV DNN — no PyTorch, no
  ultralytics. Put weights at `models/yolov8n.onnx` (see `models/README.md`) or
  pass `--weights path/to/model.onnx`. A missing model is a clean CLI error
  (exit 2); it is never a silent empty detection list. Both YOLO output layouts
  (`(1, 84, 8400)` and `(1, 8400, 84)`) are decoded, with confidence threshold,
  NMS and bounds clamping.
- **motion** uses OpenCV MOG2 background subtraction and reports `obstacle`
  regions. It detects *movement*, not object identity.
- **truth** is the synthetic ground-truth stand-in and is labelled SIMULATED.

Detector readiness is reported honestly in telemetry: `detector_provenance` is
`SIMULATED` for `truth`, `UNAVAILABLE` for `none`, and `REAL` for actual frame
detectors (onnx / yolo / motion). `detector_model` shows the short id, e.g.
`onnx:yolov8n` or `motion`.

Live webcam run with the notch HUD:

```bash
python main.py --webcam 0 --headless --telemetry-port 8765
cd frontend && npm run electron:dev
```

Honesty rules enforced in telemetry:

- the depth badge follows the depth provider, so a real camera with `--provider
  mock` stays **SIMULATED** — a real frame never promotes fabricated distance to
  ESTIMATED or MEASURED;
- depth `coverage` is `0.0` when the provider has no depth image; absent depth is
  never reported as 100% coverage;
- per-obstacle `track_id`, `bbox`, `ttc_s` and `risk_level` are sent only when
  actually computed, never invented.

Limitations: an uncalibrated webcam cannot provide metric distance. Monocular
values are ESTIMATED, never calibrated measurements, and the OAK-D stereo path
still requires the physical device (see Limitations).

## The HUD (`gui/`)

`render_hud(frame, state) -> np.ndarray` is a **pure function**: it copies the
frame, draws, and returns it. No window, no clock, no pipeline access — so the
whole layout is unit-testable headlessly.

| Panel | Shows |
|---|---|
| Decision banner | stabilized command, decision reason, pending-confirmation counter (`hold 2/3`) |
| Corridor lanes | LEFT / CENTER / RIGHT dividers and labels |
| Object overlays | risk-coloured box (`SAFE` / `CAUTION` / `CRITICAL`), `#track label`, fused distance in m, closing rate in m/s, and a **provenance badge** |
| Telemetry | provider, depth coverage + state, fps, source name, frame index |
| Alert feed | the last 5 spoken / logged announcements |

`--headless --export-dir DIR` renders the same HUD to PNGs, which is how the
layout can be reviewed without a display server.

---

## The notch HUD frontend (`frontend/`, optional)

`frontend/` is an Electron + React + TypeScript floating "dynamic notch" — a
second HUD beside the OpenCV window, same run, same numbers, styled as a
phone-style pill that expands on a hazard. It is optional: nothing starts
unless you start it.

```bash
# 1) Python side: publish telemetry on loopback (built-in scenarios only)
python main.py --scenario mixed --headless --no-audio --telemetry-port 8765

# 2) frontend side (npm install once)
cd frontend
npm run dev             # browser preview at http://localhost:5173
npm run electron:dev    # the floating notch window
```

`--telemetry-port PORT` serves one Server-Sent Events frame per processed
frame (`GET /telemetry`, plus `/health` and `POST /control`). With no bridge
answering, the UI runs its own demo simulator and switches to live on the
first frame.

Control patches from the UI are queued on the HTTP thread and applied on the
pipeline thread at the start of the next frame:

| Control | Effect |
|---|---|
| `scenario` | swaps the playing synthetic scenario (`SyntheticSource.switch_to` keeps timestamps monotonic) |
| `audio_muted` | gates future announcements (`AudioManager.enabled`) until unmuted |
| `depth_provider` | not switchable mid-run — logged and ignored; the frame keeps reporting the real provider |

The flag refuses `--replay`, `--video`, `--image-dir` and `--camera`: the frame
contract is defined in terms of the five built-in scenarios.

---

## Recording and offline evaluation

```bash
# 1) record a session (synthetic, video or live alike)
python main.py --scenario approaching_person --headless --no-audio \
               --record runs/approach.jsonl

# -> runs/approach.jsonl         MeasurementRecord per (frame, object)
# -> runs/approach.events.jsonl  per-frame trace: action, reason, annotations
```

```bash
# 2) metrics / Markdown / CSV report
python -m evaluation analyze runs/approach.jsonl --events runs/approach.events.jsonl \
       --json report.json --markdown report.md --csv summary.csv

# 3) deterministic replay
python -m evaluation replay --input runs/approach.events.jsonl
python -m evaluation replay --scenario approaching_person
python -m evaluation replay --input runs/approach.events.jsonl --scenario approaching_person
```

The measurements file and the events file are separate on purpose:
`analyze` parses a records file strictly, so a single event line in it would
reject the dataset.

`replay --input … --scenario …` asserts **determinism**: the recorded trace
and a fresh run of the same scenario must agree frame by frame on frame id,
action and reason. `MATCH` exits 0, `MISMATCH` exits 1 with the first
divergence. See [`docs/evaluation.md`](docs/evaluation.md) for the metric
definitions.

---

## Calibration and the measurement contract

`calibration/` treats a "measurement" as a **contract**, not a number:

- **`MEASURED`** — produced by real stereo hardware.
- **`SIMULATED`** — produced by a mock provider; never a physical claim.
- **`UNAVAILABLE`** — no value this frame. Never substituted with 0 or a guess.
- **`STALE`** — hardware went quiet; the old value is not reused silently.

`calibration/contract.py` issues VALID / STALE / UNAVAILABLE / INVALID
verdicts, gates fit eligibility on independent ground truth, and separates
"invalid audit state" (a protocol problem — reject the dataset) from
"invalid for fit" (reported, never silently dropped). `MeasurementRecord`
keeps `ground_truth_distance_m=None` until a human supplies truth; it is
never invented.

MEASURED and SIMULATED accuracy are reported separately and are never blended
into one physical-accuracy claim.

---

## Testing

```bash
# offline, hardware-free (default)
pytest                                   # or: python -m pytest -q
python -m unittest discover -s tests -t .

# deliberate hardware probes (requires a USB 3.x OAK-D)
python -m tests.hardware.probe_depth_stream --preview
```

- `pytest.ini` sets `testpaths`, registers the `hardware` marker and applies
  `-m "not hardware"`.
- `tests/conftest.py` **refuses to import** anything under `tests/hardware/`
  during collection. That is stronger than a marker filter: these scripts call
  `dai.Device()` or flip `ENABLE_STEREO_HARDWARE` at *import* time, and pytest
  imports a module before it can deselect it.
- Probes are named `probe_*.py`, so `unittest discover` (pattern `test*.py`)
  cannot import them either.

The suite also asserts that a headless offline run imports **no** `cv2`,
`depthai`, `ultralytics`, `torch` or `pyttsx3` (see
`tests/test_cli.py::TestLazyImports`).

---

## Hardware deployment (OAK-D)

Ready for validation, deliberately unvalidated so far.

1. **USB 3.x is mandatory.** USB 2.0 is treated as a hard failure in the
   bring-up diagnostics — not a degraded mode. Use a USB 3 cable and a USB 3
   port; hubs are a common cause of `X_LINK_DEVICE_NOT_FOUND`.
2. Install the hardware extras (this is the only place PyTorch appears):

   ```bash
   pip install -r requirements-oak.txt
   ```

3. Verify the link **before** trusting any number:

   ```bash
   python -m tests.hardware.probe_device_connection
   python -m tests.hardware.probe_depth_stream --preview
   ```

4. Run with measured stereo depth:

   ```bash
   python main.py --provider oak --visualize
   ```

   The banner switches to `MEASURED stereo`, and every distance badge reads
   `MEASURED`. If the device is missing or slow-linked, SINA exits `2` with a
   one-line error instead of looping over black frames.

5. Calibrate before drawing any safety conclusion. The thresholds in
   `config/` are development/test values (documented as such); the temporal
   and risk layers explicitly do not claim to be safety-calibrated until real
   measured data has been collected and fitted.

---

## Desktop packaging (0.3.0)

Artifacts land in `frontend/release/` (earlier versions are preserved):

- `SINA Setup 0.3.0.exe` — NSIS installer
- `SINA 0.3.0.exe` — portable build
- `win-unpacked/SINA.exe` — unpacked application

```bash
cd frontend
npm run dist      # renderer + electron bundles + installer + portable
```

The package ships the renderer, the Electron main/preload bundles and the
Python engine source under `resources/engine/` (including `gui/` and `models/`).

### Bundled Python runtime (0.4.x)

0.4.x **ships its own Python runtime**, so a clean Windows machine needs no
Python install and no `pip install`. `resources/python/` is a python.org
embeddable distribution (3.13.9) with `numpy`, `opencv-python` and `pyttsx3`
installed into `Lib/site-packages`.

Build it once (idempotent; ~70 MB, gitignored):

```bash
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/prepare-runtime.ps1
cd frontend && npm run dist
```

`npm run dist` and `npm run package` call the script automatically, so the
runtime is present in every build. The supervisor resolves an interpreter in
this order:

1. `SINA_PYTHON` (explicit override, e.g. a developer venv);
2. a bundled `resources/engine/sina-engine.exe`, if one was produced;
3. the bundled `resources/python/python.exe`;
4. a `.venv`/`venv` in the resolved `main.py`'s ancestor directories
   (repo checkout / unpacked build);
5. `python` / `py` on `PATH`.

Because the engine imports its own tree explicitly, an embedded runtime's
isolated `sys.path` is not a problem (see `main.py`).

If the engine cannot start, the HUD stays in demo/stale mode and the reason is
written to Electron's `logs/engine.log` under the app's user-data directory
(`%LOCALAPPDATA%\SINA-Notch\logs\engine.log` on Windows). Credentials are never
logged, and the telemetry bridge remains loopback-only with the per-run bearer
token.

### Engine lifecycle

The supervisor passes `--parent-pid`; the engine exits within ~2 s if Electron
disappears without running its cleanup hooks, so a forced kill cannot leave a
Python process holding the camera. Normal quit kills the process tree.

## Project layout

```text
app/           CLI, pipeline, runner, display backends, session recording
audio/         announcer gate, speaker thread, TTS/console backends
calibration/   measurement contract, capture protocol, experiment framework
camera/        frame sources (device.py) + camera/legacy/ (pre-Sprint-A stereo)
config/        dataclass thresholds and limits (development values)
depth/         DepthProvider interface, provenance, validity, factory
docs/          evaluation.md
evaluation/    records, JSONL logging, metrics, analysis, replay
gui/           HUD: theme, panels, hud (pure renderer)
models/        optional detector weights (see models/README.md)
navigation/    risk estimator, navigators, temporal stabilization
simulation/    deterministic scenarios, synthetic source, ML-free stubs
tests/         offline suite; tests/hardware/ = manual OAK-D probes
utils/         logger, fps
vision/        detectors, tracker, fusion, motion, drawing
```

---

## Limitations

- **OAK-D path not validated on hardware.** No USB 3.x port was available.
  The code path exits cleanly rather than guessing.
- **HUD window not visually reviewed.** Rendering is covered structurally and
  pixel-wise by tests (shape, dtype, immutability, visible change) and by
  exported PNGs; nobody has looked at it on a monitor yet.
- **YOLO inference and TTS were exercised only through fakes** in this
  environment; `ultralytics`/`pyttsx3` are not installed in the offline venv.
- **Thresholds are not safety-calibrated.** They are development values, and
  the code says so wherever they appear.

---

## License

MIT © 2026 Norris Richard Bar — see [`LICENSE`](LICENSE).
