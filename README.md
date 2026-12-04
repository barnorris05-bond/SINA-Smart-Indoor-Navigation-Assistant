# SINA â€” Smart Indoor Navigation Assistant

An offline-first indoor navigation aid for blind and low-vision users. SINA
watches a camera feed, fuses object detections with depth, decides what the
user should do over time, and speaks it â€” while showing an operator exactly
how confident that decision is and where its numbers came from.

> **Status: active development; the 0.4.3 r2 candidate is preserved, not current source.**
> This worktree contains newer source changes that are not in the preserved
> `frontend\release\0.4.3\` binaries. The attached OAK-D-S2 negotiates USB 2.0
> (`UsbSpeed.HIGH`); the stereo provider fails closed and remains unvalidated.
> The unreleased source is identified as `0.4.4-dev.0` (desktop) /
> `0.4.4.dev0` (Python); these are development identifiers, not a public release.
> See [Hardware deployment](#hardware-deployment-oak-d) and the
> [0.4.3 release manifest](docs/releases/SINA_0.4.3_RELEASE_MANIFEST.md).

---

## Quick Start

The fastest way to run SINA with the floating notch HUD in one command:

```powershell
# Windows PowerShell â€” starts SINA + Electron notch together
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

### Developer setup

On Windows, install Python 3.10+ and Node.js 22.12+. CI runs the suite on
**Python 3.10 and 3.13** (`pyproject.toml` declares `>=3.10`), so either works;
3.13 is the day-to-day interpreter. Create the environment and install
test/runtime dependencies:

```powershell
py -3.13 -m venv .venv      # or: py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Push-Location frontend
npm ci
npm run build
Pop-Location
```

Run the browser HUD with `npm run dev` from `frontend`; it uses the visibly
simulated in-browser data unless a telemetry bridge is configured. Run the
desktop HUD with `npm run electron:dev`. Python supports `--scenario`,
`--video`, `--image-dir`, `--webcam`, and `--camera`; only explicitly selected
inputs access hardware. Optional OAK-D support is installed with
`requirements-oak.txt`; optional YOLO support uses `requirements-vision.txt`
and an authorized local model. See [models/README.md](models/README.md).


---

## Windows USB camera support

SINA now supports standard USB webcams on Windows as a first-class input, in
addition to the OAK-D Lite. The camera subsystem selects the best available
camera at startup:

| Platform | AUTO mode selects |
|---|---|
| Windows | USB webcam (the OAK-D path is unverified on Windows in this release) |
| Linux / macOS | OAK-D Lite, then USB fallback |

**Install camera dependencies (source checkout only):**

```powershell
pip install -r requirements-windows.txt
```

**Run with a USB webcam:**

```powershell
scripts\start-windows.bat
```

Or choose the device index explicitly:

```powershell
python main.py --webcam 1
```

**Capture backends:** Media Foundation first, DirectShow as fallback. A backend
is used only if it actually delivers a frame, and the one that did is reported
in the HUD tooltip and in `/status` (`backend_name`).

**Camera permissions:** SINA captures with Python/OpenCV, so no browser-style
permission prompt appears. If the camera is blocked, the HUD banner names
Settings → Privacy & security → Camera and offers a button that opens that page.

**Camera status** is shown in the HUD pill as a colour-coded dot:
- Green — CONNECTED (USB or OAK-D)
- Amber — DISCONNECTED
- Red — ERROR (after 3 failed reconnect attempts)

The HUD's Retry re-opens the camera in the running engine — no restart needed.

The camera bridge runs on 127.0.0.1:8766 (separate from the existing telemetry
bridge on port 8765). See [docs/camera-setup.md](docs/camera-setup.md) and
[docs/troubleshooting.md](docs/troubleshooting.md) for full setup and diagnosis.

## Why this design

Two rules shape the whole codebase:

1. **Never fake a measurement.** Every distance carries a provenance badge â€”
   `MEASURED`, `SIMULATED`, `UNAVAILABLE` or `STALE`. Mock values are labelled
   as simulated in the logs, the HUD and the JSONL records. A stale reading is
   never reused silently, and "unknown" is never treated as "safe".
2. **Run without hardware, without ML, without a display.** The default run is
   a deterministic synthetic scenario through the real decision pipeline. The
   offline path does not import `depthai`, `ultralytics`, or `torch`. Core
   installation includes NumPy, OpenCV, and optional-at-runtime `pyttsx3`.

That is what makes the interesting parts â€” risk hysteresis, temporal
stabilization, announcement gating â€” testable on any laptop.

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
| Risk | `navigation/risk_estimator.py` | **sole** risk classifier (LOWâ€¦CRITICAL) |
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

The default run is the `mixed` scenario at 15 fps with the mock depth stack.
Speech is enabled by default when its runtime and audio device are available;
use `--no-audio` for log-only announcements. **No hardware is touched** unless
you pass `--camera`, `--webcam`, or `--provider oak`.

### Built-in synthetic scenarios

| Scenario | Frames | What it exercises | Golden behaviour |
|---|---|---|---|
| `approaching_person` | 90 | center-lane escalation | CONTINUE â†’ SLOW_DOWN â†’ STOP |
| `corridor_clear` | 60 | the quiet case | CONTINUE only |
| `crossing_chair` | 75 | lateral hazard | MOVE_RIGHT â†’ SLOW_DOWN â†’ MOVE_LEFT |
| `mixed` | 120 | everything, incl. de-escalation | â€¦ â†’ STOP â†’ CONTINUE |
| `static_hazards` | 45 | steady side obstacle | MOVE_RIGHT |

```bash
python main.py --list-scenarios
python main.py --scenario approaching_person --visualize
python main.py --scenario crossing_chair --headless --no-audio --max-frames 30
```

### Recorded video / image folders

```bash
python main.py --video corridor.mp4 --detector yolo --weights models/authorized-model.pt
python main.py --image-dir frames/ --headless --no-audio
```

Recorded video and image folders default to the motion heuristic, not YOLO.
For authorized model-backed detection, install `requirements-vision.txt` and
provide a local model explicitly. The synthetic path never loads a model.

---

## CLI reference

`python main.py --help` shows the same table.

| Flag | Values | Default | Meaning |
|---|---|---|---|
| `--provider` | `mock`, `oak`, `monocular` | `mock` | distance source. `mock` = **SIMULATED**; `monocular` = **ESTIMATED**; `oak` = **MEASURED** only while depth is available (requires USB 3.x) |
| `--scenario` | `NAME` | `mixed` | built-in synthetic scenario |
| `--replay` | `FILE.json` | â€” | synthetic scenario loaded from JSON |
| `--video` | `PATH` | â€” | video file input (lazy OpenCV) |
| `--image-dir` | `DIR` | â€” | directory of images, natural filename order |
| `--camera` | flag | off | live OAK-D RGB only; depth still from `--provider` |
| `--webcam` | `INDEX_OR_URL` | off | live USB webcam index or IP stream URL |
| `--list-scenarios` | flag | â€” | print scenarios and exit |
| `--detector` | `auto`, `onnx`, `yolo`, `motion`, `truth`, `none` | `auto` | `auto` = `truth` for synthetic, `motion` otherwise unless explicit local model weights are supplied |
| `--weights` | `PATH` | â€” | explicit local model; verify its authorization before use |
| `--mock-mode` | `auto`, `scenario`, `bbox`, `depthmap` | `auto` | mock depth strategy; `auto` = `depthmap` for scenarios |
| `--loop` | flag | off | restart finite sources (combine with `--max-frames`) |
| `--max-frames` | `N` | â€” | stop after N frames |
| `--headless` | flag | off | no window; prints decision changes + summary |
| `--visualize` | flag | on unless headless | live HUD window (`q` / `Esc` quits) |
| `--export-dir` | `DIR` | â€” | write HUD-rendered PNGs (`frame_000000.png`, â€¦) |
| `--record` | `PATH.jsonl` | â€” | write measurement records + `PATH.events.jsonl` trace |
| `--no-audio` | flag | off | log-only announcements (no speech engine) |
| `--quiet` | flag | off | suppress banner and reports |

Exit codes: `0` success, `2` usage/input/startup error (one line, no traceback).

`--headless` and `--visualize` are mutually exclusive, as are the input
flags (`--scenario` / `--replay` / `--video` / `--image-dir` / `--camera` / `--webcam`).

---

## Detector selection

`--detector auto` resolves at plan time, never at the first frame:

| Input | `auto` chooses |
|---|---|
| synthetic (`--scenario`, `--replay`) | `truth` (ground-truth stand-in) |
| webcam / video / images / OAK-D | `motion`, unless an explicit `--weights` path resolves to an ONNX or local YOLO model |

`auto` does not select repository-local weights implicitly. The tracked
`yolo11n.pt` file has no verified provenance/license in this project and is not
selected automatically. Explicit model use requires a local path and the
operator to verify its authorization. A motion result is always labelled
`HEURISTIC`, never model inference.

Explicit values: `--detector onnx | yolo | motion | truth | none`.
YOLO requires `--weights` and the optional vision dependencies. The repository
does not validate the license or provenance of local weights.

- **onnx** runs YOLOv8 / YOLO11 models through OpenCV DNN â€” no PyTorch, no
  ultralytics. Put weights at `models/yolov8n.onnx` (see `models/README.md`) or
  pass `--weights path/to/model.onnx`. A missing model is a clean CLI error
  (exit 2); it is never a silent empty detection list. Both YOLO output layouts
  (`(1, 84, 8400)` and `(1, 8400, 84)`) are decoded, with confidence threshold,
  NMS and bounds clamping.
- **motion** uses OpenCV MOG2 background subtraction and reports `obstacle`
  regions. It detects *movement*, not object identity.
- **truth** is the synthetic ground-truth stand-in and is labelled SIMULATED.

Detector readiness is reported honestly in telemetry: `MODEL` for ONNX/YOLO,
`HEURISTIC` for motion, `SIMULATED` for synthetic truth, and `UNAVAILABLE`
when no valid output exists. `detector_model` shows the short id, e.g.
`onnx:yolov8n` or `motion`.

Live webcam run with the notch HUD:

```bash
python main.py --webcam 0 --headless --telemetry-port 8765
cd frontend && npm run electron:dev
```

Honesty rules enforced in telemetry:

- the depth badge follows the depth provider, so a real camera with `--provider
  mock` stays **SIMULATED** â€” a real frame never promotes fabricated distance to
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
frame, draws, and returns it. No window, no clock, no pipeline access â€” so the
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

`frontend/` is an Electron + React + TypeScript floating "dynamic notch" â€” a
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
| `depth_provider` | not switchable mid-run â€” logged and ignored; the frame keeps reporting the real provider |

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

`replay --input â€¦ --scenario â€¦` asserts **determinism**: the recorded trace
and a fresh run of the same scenario must agree frame by frame on frame id,
action and reason. `MATCH` exits 0, `MISMATCH` exits 1 with the first
divergence. See [`docs/evaluation.md`](docs/evaluation.md) for the metric
definitions.

---

## Calibration and the measurement contract

`calibration/` treats a "measurement" as a **contract**, not a number:

- **`MEASURED`** â€” produced by real stereo hardware.
- **`SIMULATED`** â€” produced by a mock provider; never a physical claim.
- **`UNAVAILABLE`** â€” no value this frame. Never substituted with 0 or a guess.
- **`STALE`** â€” hardware went quiet; the old value is not reused silently.

`calibration/contract.py` issues VALID / STALE / UNAVAILABLE / INVALID
verdicts, gates fit eligibility on independent ground truth, and separates
"invalid audit state" (a protocol problem â€” reject the dataset) from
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

### Continuous integration (`.github/workflows/ci.yml`)

| Job | What runs |
|---|---|
| `python (3.10)` / `python (3.13)` | `pip install -r requirements-dev.txt`, `pytest`, `unittest discover`, `compileall` |
| `frontend` | `npm ci`, both `npm audit` runs, `npm run build`, the six Node test scripts |

- Triggered on **push** (branch tip as pushed) and **pull_request** (the merge
  commit GitHub synthesises against `main`). Both are intentional; a
  `concurrency` group cancels superseded runs instead of removing coverage.
- The Python jobs install only `requirements-dev.txt` â€” no `depthai`,
  `ultralytics`, `torch`, camera, weights or network access. Hardware probes
  stay isolated under `tests/hardware/` and are never collected.
- A failing run uploads `pytest-<version>.xml` as an artifact.
- Reproduce a job exactly:

  ```powershell
  python -m pip install -r requirements-dev.txt
  python -m pytest -q
  python -m unittest discover -s tests -t .
  python -m compileall -q app audio camera config depth evaluation gui navigation simulation utils vision main.py run_sina_notch.py
  ```

  A clone is the honest equivalent of a CI checkout: it has none of your
  ignored files. Model weights (`*.pt`, `*.onnx`) are never tracked, so
  path-resolution tests must pass with **no** weights present.

---

## Hardware deployment (OAK-D)

Ready for later validation, but not accepted: the attached OAK-D-S2 negotiates
USB 2.0 (`UsbSpeed.HIGH`). Stereo initialization is refused unless USB 3.x is
confirmed; RGB operation remains separate.

1. **USB 3.x is mandatory.** USB 2.0 is treated as a hard failure in the
   bring-up diagnostics â€” not a degraded mode. Use a USB 3 cable and a USB 3
   port; hubs are a common cause of `X_LINK_DEVICE_NOT_FOUND`.
2. Install the OAK-D hardware dependency:

   ```bash
   pip install -r requirements-oak.txt
   ```

   This does not install a model inference runtime. To use authorized YOLO
   weights for video or RGB input, separately install
   `requirements-vision.txt`.

3. Verify the link **before** trusting any number:

   ```bash
   python -m tests.hardware.probe_device_connection
   python -m tests.hardware.probe_depth_stream --preview
   ```

4. Run with measured stereo depth:

   ```bash
   python main.py --provider oak --visualize
   ```

   The banner reports `MEASURED stereo` only while depth frames are available.
   A missing device is a clear startup error; an unconfirmed/slow USB link
   keeps RGB operation available and reports stereo depth as `UNAVAILABLE`.

5. Calibrate before drawing any safety conclusion. The thresholds in
   `config/` are development/test values (documented as such); the temporal
   and risk layers explicitly do not claim to be safety-calibrated until real
   measured data has been collected and fitted.

---

## Windows desktop distribution

The Windows x64 **0.4.3 r2 engineering candidate** was built and accepted
before the newer Phase 14 source changes. Its unsigned installer and portable executable are in the
ignored `frontend/release/0.4.3/` directory; they have **not** been published
or uploaded. The latest public GitHub release remains `v0.4.0` with no binary
assets, so local paths are not download links. Dependency advisories have
been remediated and the final full and production npm audits report zero
findings. The physical webcam path, the native transparent overlay and IPC
sender rejection were accepted on one Windows machine (single 125% display).
An OAK-D-S2 is attached and boots, but it negotiates a USB 2.0 link
(`UsbSpeed.HIGH`), so the stereo pipeline refuses to start and depth is
reported UNAVAILABLE: physical depth remains unvalidated.
Public distribution is still not recommended: the binaries are unsigned. See the
[acceptance report](docs/SINA_WEB_SIMULATOR_DOWNLOADS_AND_FINAL_ACCEPTANCE.md),
[0.4.3 candidate manifest](docs/releases/SINA_0.4.3_RELEASE_MANIFEST.md), and
[historical 0.4.2 manifest](docs/releases/SINA_0.4.2_RELEASE_MANIFEST.md) for
artifact hashes, test results, and remaining limitations.

The historical 0.3.0 build produced:

- `SINA Setup 0.3.0.exe` â€” NSIS installer
- `SINA 0.3.0.exe` â€” portable build
- `win-unpacked/SINA.exe` â€” unpacked application

```bash
cd frontend
npm run dist      # renderer + electron bundles + installer + portable
```

The Windows package includes the renderer, Electron main/preload bundles,
Python engine source, and an embedded Python runtime. The 0.4.3 artifacts do
**not** include ONNX model weights. Their default synthetic scenario uses
generated data and is not a camera or mobility-safety test. This source is
newer than r2; build a separately versioned candidate after acceptance and
never point the new build at the preserved `release/0.4.3` directory.

### Bundled Python runtime (0.4.x)

0.4.x **ships its own Python runtime**, so the built-in synthetic scenario
needs no separate Python install or `pip install`. `resources/python/` is a
python.org embeddable distribution (3.13.9) with `numpy`, `opencv-python` and
`pyttsx3` installed into `Lib/site-packages`. Camera/OAK-D and model-backed
perception still require separate hardware acceptance; no ONNX weights are
bundled in the current 0.4.3 artifacts.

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

- **OAK-D stereo depth not validated on hardware.** An OAK-D-S2
  (`184430102190ED0F00`, RVC2, IMX214 + 2Ã— OV7251) is attached and boots, but it
  enumerates as `UsbSpeed.HIGH` (USB 2.0) and USB 3.x is mandatory for stereo.
  The camera manager now refuses to build the stereo branch on an unconfirmed
  link and reports depth UNAVAILABLE (before, DepthAI dropped the XLink
  connection and reconnected in a loop until the run was killed). The USB
  webcam path was exercised in the current Python source: ASUS FHD, 640Ã—480
  at ~31 fps, clean release, no frames persisted. That does not validate the
  preserved 0.4.3 r2 packaged binaries against the newer Phase 14 source.
- **Overlay accepted on one display only.** Transparency, frameless/topmost
  behaviour, focus avoidance and 125% DPI scaling were verified, and the idle
  pill was visually reviewed over a real application window (dark glass, no
  opaque rectangle, no clipping). Multi-monitor, other scalings, the expanded
  panels and the interactive installer wizard were not reviewed.
- **Phase 14 source is packaged separately from the frozen r2 binaries.** A
  `0.4.4-dev.0` development build now exists in the gitignored
  `frontend/release/development/` output (`npm run dist`): renderer, Electron
  bundles and embedded runtime. Its unpacked build (`win-unpacked/SINA.exe`)
  passed the packaged smoke checks (preload bridge, secure defaults, CSP,
  blocked navigation, healthy engine, authenticated SIMULATED telemetry,
  restart, shutdown, no orphans). The **portable** exe launches and serves the
  renderer, but the smoke harness's 60 s CDP attach window is shorter than the
  first-run self-extraction of the 168 MB SFX, so the portable was verified by
  hand rather than end-to-end. Neither artifact is signed, published or a
  replacement for `release/0.4.3/`, which keeps its own 0.4.3 content.
- **YOLO inference and TTS were exercised only through fakes** in this
  environment; `ultralytics`/`pyttsx3` are not installed in the offline venv.
- **Thresholds are not safety-calibrated.** They are development values, and
  the code says so wherever they appear.

---

## License

MIT Â© 2026 Norris Richard Bar â€” see [`LICENSE`](LICENSE).
