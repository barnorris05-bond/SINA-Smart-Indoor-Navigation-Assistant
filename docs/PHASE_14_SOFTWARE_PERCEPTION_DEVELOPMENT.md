# SINA Phase 14 — Software-Only Perception and Navigation

**Status:** development work on the preserved 0.4.3 r2 baseline. This is not a
new release, and none of the r2 artifacts or release evidence was changed.
OAK-D stereo validation remains deferred.

## 1. Executive summary

Phase 14 hardens the RGB capture-to-HUD path and makes perception failures
explicit. Camera frames are delivered once from a bounded latest-frame slot;
detections retain provider and frame provenance; invalid model output and
missing model files cannot become valid detections; stale distances are
withdrawn; and unavailable or insufficient live perception produces
conservative `SLOW_DOWN` guidance. Monocular output remains an estimate, never
a stereo measurement.

## 2. Repository and Git state

- Canonical worktree: `C:\Users\Norris\copilot-worktrees\SINA-Smart-Indoor-Navigation-Assistant\barnorris05-bond-reimagined-sniffle`
- Branch: `barnorris05-bond-web-simulator-acceptance`
- Baseline HEAD: `9a8bdccab890541049366c0d4c3e5dc20676a939`
- Project version: `0.4.3`
- Existing uncommitted changes and release artifacts were preserved. No commit,
  push, tag, release, upload, deployment, or binary rebuild was performed.

## 3. Architecture findings

The runtime flow is camera/source → `Frame` → detector → detection validation
and tracking → distance fusion → motion/risk/navigation → `FrameResult` →
telemetry bridge → Electron/React HUD. The key reliability gaps addressed were
frame replay and stale perception, lost detection metadata, invalid inference
results that could look successful, unavailable distance retaining an old
number, model failure not being represented in telemetry, and stale HUD frames
retaining old obstacles or decisions.

## 4. Implemented changes

- Webcam startup now fails clearly if no first frame arrives. A single
  synchronized latest-frame slot bounds capture buffering; each sequence is
  delivered once, overwritten frames are counted, capture time uses a
  monotonic clock, and transient live-source `None` reads do not terminate the
  runner.
- The pipeline records inference/processing latency and degrades guidance when
  detection is unavailable, filtered, or empty from a model/heuristic provider.
- Model initialization and inference failures are logged and surfaced as
  `MISSING` or `INITIALIZATION_FAILED`; subsequent frames do not repeatedly
  retry a broken model or emit fabricated detections.
- Detection validation rejects malformed outputs, invalid confidence/class
  IDs, and degenerate/out-of-frame boxes; it clips valid bounds, removes
  duplicates, and preserves class, source, frame index, timestamp, and
  provenance.

## 5. Object detection providers

| Provider | Provenance | Meaning |
|---|---|---|
| YOLO / ONNX | `MODEL` | Model-backed output only after successful initialization/inference |
| Motion detector | `HEURISTIC` | Moving-region heuristic; not object recognition |
| Truth detector / browser fixtures | `SIMULATED` | Synthetic test data only |
| Null detector or failed model | `UNAVAILABLE` | No valid detection output |

Empty model output is distinct from failure (`EMPTY` vs `UNAVAILABLE`), but
does not assert that a path is clear. Low-confidence/invalid output is
`FILTERED`. Every emitted object carries confidence and detector provenance;
frame identity is included when available.

## 6. Model installation and limitations

The worktree contains the existing root `yolo11n.pt`, but its license and
redistribution authorization were not verified in Phase 14; this work neither
used it for inference nor asserts that it is authorized. No ONNX file is
present. No weights were downloaded or bundled.

Before using a model, independently verify its provenance/license and install
it locally. For YOLO, pass the authorized local file explicitly, for example
`python main.py --detector yolo --weights models\authorized-model.pt`.
For ONNX use `python main.py --detector onnx --weights models\authorized.onnx`.
The ONNX decoder expects a YOLO-style `(1, 4+classes, anchors)` or
`(1, anchors, 4+classes)` tensor; verify input size, output layout, class order,
and license for the selected export. Missing model files are rejected before
Ultralytics can fetch weights. See `models/README.md`.

The monocular provider uses the configured indoor metric-depth model only from
the local Transformers cache (`local_files_only`). A missing checkpoint,
invalid output, or invalid scale is `UNAVAILABLE`; there is no object-size /
pinhole fallback. Its output is `ESTIMATED`, and the default scale is not
camera calibration. Install/cache only a model authorized for this use and
validate its local metric scale before relying on its estimates.

## 7. Monocular estimation

The provider validates nonempty RGB frames and 2-D finite-positive model maps,
attempts inference once per frame, scales bounding boxes into map coordinates,
and rejects stale frames and invalid ROIs. Estimated distance is smoothed with
a 0.5 EMA per continuously observed track; smoothing resets when a track is
absent. Measurements remain `ESTIMATED`; stereo remains separately
`MEASURED`, browser/test distances are `SIMULATED`, and missing estimates are
`UNAVAILABLE`/`STALE`.

## 8. Navigation interpretation

`MODEL`/`HEURISTIC` detections that are missing, filtered, or empty do not
produce a “clear path” decision; they yield `SLOW_DOWN` with an explicit
reason. Valid detections retain left/center/right positions and confidence.
The existing temporal navigator consumes current, validated observations;
stale or unavailable distances cannot be reused as current measurements.
This remains an assistive prototype and is not collision avoidance, a
guaranteed safe route, or a certified life-safety system.

## 9. Telemetry and HUD

Python telemetry now carries current camera, detector, detection, depth, and
model status, object confidence/class/frame association, inference and
processing latency, capture-to-telemetry latency, processing FPS, queue length,
and dropped-frame count where available. Root distance provenance follows the
active depth provider and current coverage/health, not static initialization
flags. The Electron supervisor continues to own engine lifecycle status.

When telemetry becomes stale, the renderer withdraws the decision, alert, and
frame-associated obstacles; camera/detection state becomes stale unless it was
already explicitly unavailable. The existing transparent Electron overlay and
visual identity are preserved. The HUD labels unavailable distances rather
than rendering a fabricated number.

## 10. Browser simulator

The browser-only profile selector provides deterministic synthetic states for:
normal RGB, camera unavailable, camera disconnected, stale perception, fixture
detection, empty output, low confidence, simulated monocular, stereo
unavailable, simulated distance, engine disconnected, telemetry recovery,
model missing, and model initialization failure. Simulator values and fixtures
are marked `SIMULATED`; OAK-D in a browser is explicitly unavailable. These
profiles exercise UI states and are not hardware/model tests.

## 11. Performance measurements

Fresh local runs on 2026-12-02:

- Live `webcam:0`, motion heuristic, mock depth, 30 frames: **30.2 FPS**,
  **5.2 ms** mean inference, **5.6 ms** mean pipeline time, **3 dropped
  frames**. It reported 34 heuristic detections over 30 frames; all 34 distances
  were `UNAVAILABLE`. The physical camera make/model was not independently
  confirmed.
- Synthetic `corridor_clear`, truth detector, 60 frames: **2700.1 FPS** in
  **0.02 s**; latency rounded to **0.0 ms** at the runner's display precision.
  This is synthetic throughput only, not camera/model performance.

Capture-to-telemetry timing and queue/drop counters are available in telemetry.
CPU/memory utilization, cold engine startup, and camera-disconnect recovery
duration were not measured. No ONNX inference performance is claimed.

## 12. Automated tests and fresh results

- Full Python `pytest`: **807 passed; 16 subtests passed**.
- Frontend/Electron production build: passed.
- Simulator profiles: **4 passed**; stale-state handling: **2 passed**.
- Electron security policy: **5 passed**; window geometry: **9 passed**.
- Backend API routing: **3 passed**.
- Browser canvas: locally exercised the fixture, missing-model, and OAK-D
  unavailable profiles; fixture objects showed simulated provenance and no
  distance, and unavailable states showed no tracked objects. No browser
  camera or hardware measurement was performed.

## 13. Hardware-dependent functionality

The RGB webcam was available for the short `webcam:0` run above; camera
identity was not confirmed. Physical camera unplug/replug was not tested.
OAK-D stereo initialization, calibration, and depth frames were not attempted
in this phase because USB 3.x validation is deferred.

## 14. Documentation updated

This Phase 14 development note and `models/README.md` were updated. Historical
0.4.3 r2 release results, manifests, and artifacts were not edited.

## 15. Remaining technical debt

- Verify license/provenance for the existing YOLO checkpoint before use or
  distribution; obtain an authorized model for real object detection.
- No ONNX model, real ONNX inference, or approved monocular model/cache was
  validated.
- Validate camera-specific color format, calibration, and disconnect/recovery
  on the target ASUS webcam; make/model was not established by this run.
- Measure CPU and memory, engine startup/recovery, and end-to-end telemetry
  latency under sustained live operation.
- OAK-D stereo remains hardware-blocked/deferred; no stereo performance or
  physical-depth claim is made here.

## 16. Recommended next development phase

Phase 15 should first secure an explicitly authorized local detector model and
evaluate it on a reproducible, licensed RGB fixture set, then profile sustained
camera-to-HUD behavior (including disconnect/recovery and resource use).
Stereo integration should resume only after the hardware/link prerequisite is
available. Preserve the same fail-closed provenance and no-safety-claims
policy.
