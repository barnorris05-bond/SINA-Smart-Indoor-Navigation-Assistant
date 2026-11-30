# SINA — Full Integration & Acceptance Report

**Date:** 2026-11-30
**Repository:** `C:\Users\Norris\Projects\SINA-Smart-Indoor-Navigation-Assistant`
**Branch:** `main` (ahead of `origin/main`; nothing pushed, nothing deployed)
**Engine version:** 0.2.0 → **0.3.0**

> This report distinguishes **measured**, **estimated**, **simulated**, **unavailable** and **not tested**. No claim here is based on packaging success alone.

---

## A. Executive summary

The previous agent's work was recovered intact (9 modified files, 2 new detector modules, an ONNX model). The Python suite's two failures were real but narrow: `tests/test_cli.py` asserted the *old* `auto` → `yolo` policy after the code changed `auto` to prefer ONNX. That was the entire baseline failure (751 passed / 2 failed).

Fixing that surfaced four genuine integration defects, all now fixed:

1. **Telemetry dropped the new obstacle detail** — the bridge and TypeScript types accepted `track_id`, `bbox`, `ttc_s`, `risk_level`, but `_obstacles()` never emitted them. Tracked objects reached the HUD with no identity.
2. **Provenance could be promoted by a live camera** — a webcam with mock depth reported root provenance `ESTIMATED`, presenting fabricated distance as estimated. It now follows the depth provider exactly (`SIMULATED`).
3. **Coverage fabricated 100%** — a provider with no depth frame reported full coverage. It is now `0.0`.
4. **The packaged app could not run its engine** — `gui/` was missing from `extraResources`, so `app/display.py` raised `ModuleNotFoundError: No module named 'gui'` inside the packaged tree.

Also fixed: ONNX decoding assumed a single output layout; an explicit `--detector onnx` without a model crashed on the first frame instead of failing at plan time; and the supervisor contained hardcoded developer paths.

**Verified on real hardware:** USB webcam at 640×480 (~30 fps) → ONNX YOLOv8n → person 0.88 → track id 1 → CRITICAL risk → authenticated SSE frame, plus the same path from the **packaged** engine tree. The packaged Electron app launched, started the Python engine and served `/health`.

**Not verified:** the transparent overlay was not visually inspected in this session (no screenshot of the native window was taken), OAK-D stereo (no device), and metric distance accuracy (no calibration).

---

## B. Handoff recovery

| Item | Result |
|---|---|
| Branch / HEAD | `main` @ `ba89e0b` (`build(release): bump version to 0.2.0 …`), ahead 3 of `origin/main` |
| Working tree at start | 9 modified files, 3 untracked (`vision/onnx_detector.py`, `vision/motion_detector.py`, `models/yolov8n.onnx`) |
| Destructive commands | none (no reset/checkout/clean) |
| Handoff commit hashes | `374399b`, `5c8030d`, `a6d6b6b`, `ba89e0b` all present and intact |
| Existing installers | 0.1.0 / 0.2.0 preserved; 0.3.0 built alongside |

A second, stale clone exists at `C:\Users\Norris\SINA-Smart-Indoor-Navigation-Assistant` (HEAD `c833c0d`, no `frontend/`, no Electron). It was **not** modified; all work was done in the path specified in the brief.

---

## C. Root causes (with evidence)

| # | Defect | Evidence | Root cause |
|---|---|---|---|
| 1 | 2 failing CLI tests | `('camera','mock','onnx') != ('camera','mock','yolo')` | Tests encoded the pre-0.3 policy; `auto` now prefers a present ONNX model |
| 2 | Obstacle detail never reached the HUD | `_obstacles()` built a 5-key dict | Feature added to bridge + TS types but not to the producer |
| 3 | Simulated depth labelled ESTIMATED | `elif … is_live and detector_provenance == "REAL"` | Proximity of a real frame promoted provenance independently of depth |
| 4 | Coverage 100% with no depth image | `depth_coverage(None) == 1.0` | Defensive fallback chosen over an honest "no valid data" |
| 5 | Packaged engine crashed | `ModuleNotFoundError: No module named 'gui'` | `gui/**/*` absent from electron-builder `extraResources` filter |
| 6 | ONNX layout fragility | decoder only handled `(1,84,8400)` | Assumed one export layout; no shape validation |
| 7 | Explicit onnx crash | detector loads lazily in `detect()` | No plan-time model validation |
| 8 | Hardcoded dev path | `~/Projects/SINA-…/main.py`, `…/.venv` | Convenience fallback left in the supervisor |

---

## D. Implementation

| File | Change | Reason | Impact |
|---|---|---|---|
| `vision/onnx_detector.py` | Normalise `(1,84,8400)`, `(1,8400,84)` and batch-less exports; reject non-YOLO shapes; skip non-finite rows | Layout robustness | Real models decode reliably; malformed output is loud, not silently empty |
| `app/cli.py` | Plan-time ONNX model check; `motion`/`onnx` wiring (recovered) | Clean failure | Exit 2 with a one-line message instead of a first-frame crash |
| `app/telemetry.py` | Emit `track_id`/`bbox`/`ttc_s`/`risk_level`; root provenance = depth provenance; coverage 0.0 without a depth frame; short detector id | Complete the bridge contract; honesty | HUD shows tracked identities and never fabricates depth provenance/coverage |
| `app/telemetry_bridge.py` | Optional obstacle fields validated | Contract | Absent values stay absent |
| `camera/webcam.py` | DirectShow, EMA FPS, `is_stale`, reconnect, clean release (recovered) | Resilience | Real 640×480 capture at ~30 fps with recovery |
| `depth/monocular_provider.py` | Pinhole fallback labelled `ESTIMATED` (recovered) | Honesty | Never labelled MEASURED |
| `frontend/electron/engineSupervisor.ts` | Removed hardcoded user-profile paths; ancestor `.venv` discovery | Portability | Packaged-from-repo build finds the project venv generically |
| `frontend/package.json` | Added `gui/**/*`, `models/**/*`; version 0.3.0 | Packaging correctness | Engine import graph complete; ONNX model shipped |
| `frontend/src/components/ExpandedPanel.tsx` | Show depth provenance and camera source | Surface existing data | HUD explains what the numbers are |
| `tests/test_cli.py` | Deterministic auto-detector matrix; explicit-onnx error | Fix stale expectations | Tests assert the real policy, not the environment |
| `tests/test_telemetry_wiring.py` | Rich obstacle contract, provenance, coverage 0.0 | Match corrected schema | Regression cover for the fixes |
| `tests/test_detectors_offline.py` (new) | 3 layouts, malformed output, non-finite/empty, MOG2 | Detector coverage | Hardware-free proof of decoding |

---

## E. Python runtime

- CLI plan → source → provider → detector → pipeline → run loop → telemetry, `finally` cleanup.
- Packaged tree run: `python main.py --scenario corridor_clear --headless --no-audio --quiet --max-frames 5` → **exit 0**.
- Real run: `--webcam 0 --headless --telemetry-port 8791 --telemetry-token …` → 900 frames, clean exit.
- `main.py --detector onnx` without a model → exit 2 with an actionable message.

## F. Camera

| Property | Result |
|---|---|
| Device | USB webcam index 0 |
| Backend | `cv2.CAP_DSHOW` (Windows) |
| Resolution | 640×480×3 (confirmed on 10 consecutive reads) |
| Measured FPS | 30.4 (probe), 19.7–20.7 in the pipeline (ONNX CPU cost, headless) |
| Freshness | `is_stale=False` during capture; timestamps advanced every read |
| Release | `close()` released the device; no camera held afterwards |

## G. Perception

- ONNX: `models/yolov8n.onnx` (12.8 MB) loaded via `cv2.dnn` (no torch). On a live frame: **person, confidence 0.88**, bbox (95,114)–(550,479).
- Motion: MOG2 produced `obstacle` regions on moving content; labelled `obstacle` (movement, **not** identity).
- Tracker: stable `track_id = 1` across frames; detections without distance are omitted from telemetry.
- Auto policy: `truth` (synthetic) → `onnx` (model) → `yolo` (ultralytics) → `motion`.

## H. Depth

- `mock` → **SIMULATED** (default; used in the webcam test — the badge stays SIMULATED).
- `monocular` → **ESTIMATED**; pinhole fallback also ESTIMATED, never MEASURED.
- `oak` → **MEASURED** only when the provider reports an available depth stream; otherwise UNAVAILABLE. **No OAK-D was present, so stereo depth was not exercised.**
- Coverage is the valid-pixel ratio of the latest depth frame; `0.0` when there is none.
- No metric-distance claim is made for a webcam.

## I. Telemetry

Live sample (`seq 87`), authenticated SSE on loopback:

```json
{"seq":87,"scenario":"__external__","provenance":"SIMULATED",
 "camera_provenance":"REAL","detector_provenance":"REAL",
 "depth_provenance":"SIMULATED","detector_model":"onnx:yolov8n",
 "camera_source":"webcam:0","fps":19.9,"coverage":0.0,"decision":"STOP",
 "obstacles":[{"id":1,"label":"person","region":"CENTER","distance_m":1.2,
               "closing_mps":0.0,"track_id":1,"bbox":[69,42,636,478],
               "risk_level":"CRITICAL"}]}
```

- `/health` → `{"ok": true}`; `/telemetry` without the token → **401**.
- Server binds loopback; Host and Origin validated; control patches validated.

## J. Electron

- Renderer typecheck + Vite build + main/preload bundles: pass.
- Packaged app launched: supervisor resolved the project `.venv` from the entry point's ancestors, spawned `resources/engine/main.py`, `/health` returned `{"ok": true}`.
- Engine log written to `%LOCALAPPDATA%\SINA-Notch\logs\engine.log`.
- After `taskkill /T`, no `SINA.exe` and no `python main.py` process remained; port 8765 closed.
- **Not verified:** the transparent overlay itself (always-on-top, click-through, drag, multi-monitor). No visual check was performed.

## K. Frontend

- Existing HUD not redesigned. Expanded panel gained depth provenance + camera source.
- Stale link handling, demo fallback and `STALE` decision withdrawal were read, not changed.
- **Not visually verified.**

## L. Testing

| Command | Result |
|---|---|
| `pytest -q` (baseline, before fixes) | **2 failed, 751 passed** |
| `pytest -q` (final) | **765 passed, 16 subtests**, 21.9 s |
| `npm run build` (tsc + Vite + esbuild) | pass |
| `npm run package` | pass |
| `npm run dist` (nsis + portable) | pass |
| Webcam probe | 640×480, ~30 fps, 10/10 frames |
| ONNX on live frame | person 0.88 |
| SSE + auth probe | 3 frames; 401 without token |
| Packaged engine, synthetic | exit 0 |
| Packaged engine, webcam + ONNX + SSE | frames with `bbox`/`track_id`/`risk_level` |
| Packaged Electron app | engine healthy on 8765 |

Hardware-tested: webcam capture, ONNX inference, telemetry. Mock-only: distance, risk, tracking semantics. Not tested: OAK-D, calibrated accuracy, overlay visuals, installer UI.

## M. Performance

Measured only: pipeline ~19.7–20.7 FPS headless with ONNX CPU on this machine (camera itself ~30 FPS); ~0.5 s first-frame readiness; packaged app to healthy engine < 20 s. No micro-benchmarks were re-run, so earlier per-component timings are not restated as current.

## N. Packaging

| Artifact | Size (bytes) |
|---|---|
| `frontend/release/SINA Setup 0.3.0.exe` | 101,692,249 |
| `frontend/release/SINA 0.3.0.exe` (portable) | 93,204,500 |
| `frontend/release/SINA Setup 0.3.0.exe.blockmap` | 106,903 |
| `frontend/release/win-unpacked/SINA.exe` | 190,557,184 |

0.1.0 and 0.2.0 artifacts untouched. Installer is **unsigned** (SmartScreen warning expected).

## O. Security

- Loopback-only telemetry; bearer token; Host/Origin validation; 401 verified.
- Electron: context isolation, no node integration in the renderer (existing setup, unchanged).
- No secrets added; diff scanned. Model download instructions point to a local export script, no auto-download.
- Residual: the engine accepts `--telemetry-token` on the command line (visible to the same user in the process list); `SINA_BRIDGE_TOKEN` is the alternative.

## P. Documentation

- `README.md`: detector selection, honesty rules, desktop packaging, Python requirement.
- `models/README.md`: ONNX resolution/export and fallback.
- `CHANGELOG.md`: 0.3.0 entry.
- This report.

## Q. Git

- Branch `main`; commits created locally only. No push, no deploy, no release publication.
- `models/*.onnx` is now gitignored (13 MB, optional weight); `frontend/release/` was already ignored.
- `.agents/` (previous agent's task notes) left untracked and unmodified.

## R. Remaining blockers / honest gaps

1. **OAK-D stereo** — no device; `MEASURED` path unexercised.
2. **Overlay visuals** — the transparent window, click-through, drag, always-on-top and multi-monitor behaviour were not visually inspected this session.
3. **Standalone Python runtime** — the installer bundles engine *source*, not an interpreter. A clean machine needs `SINA_PYTHON` or a `PATH` Python with `requirements.txt`, or a PyInstaller `sina-engine.exe` at `resources/engine/` (already supported by the supervisor).
4. **Installer signing** — unsigned; SmartScreen will warn.
5. **Distance accuracy** — simulated/estimated only; no calibration evidence.
6. **Motion detection** — reports movement, not object identity; high false-positive rate on texture/lighting change is expected.

## S. Acceptance status

**INTEGRATED — HARDWARE VALIDATION PENDING**

Why: the full path is connected and exercised on real webcam hardware — capture → ONNX → tracking → risk → authenticated telemetry — from both the source tree and the packaged engine, and the suite is green (765). Packaging now produces a runnable app on this machine. It is not "FULLY VALIDATED" because the OAK-D stereo path, calibrated distance accuracy and the overlay's visual behaviour were not validated, and the desktop app still depends on an external Python runtime.
