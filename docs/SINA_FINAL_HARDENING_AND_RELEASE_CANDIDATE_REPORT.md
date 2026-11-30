# SINA — Final Hardening & Release-Candidate Report

**Date:** 2026-11-30
**Repository:** `C:\Users\Norris\Projects\SINA-Smart-Indoor-Navigation-Assistant`
**Branch:** `main` (local commits only; nothing pushed, deployed or published)
**Version:** 0.3.0 → **0.4.0**

> Evidence classes used below: **measured** (tool output), **tested** (automated test), **inspected** (code/config read), **not tested**.

---

## 1. Executive summary

The 0.3.0 release candidate was connected and working, but four release blockers remained: a package that still needed an external Python, an engine that could outlive a force-killed app, a HUD that could silently show *simulator* data, and a CRITICAL risk badge whose distance was fabricated by the mock provider on a live camera.

All four were addressed in 0.4.0:

1. **Bundled Python runtime** — the installer now ships Python 3.13.9 + numpy/opencv/pyttsx3 in `resources/python/`. Verified: the packaged app launched its engine with `...\resources\python\python.exe`, no system Python involved.
2. **Orphan prevention** — `--parent-pid` watchdog. Verified: `taskkill /F` on the Electron main *only* left **0** engine processes within 1 s and port 8765 closed.
3. **Simulator honesty** — the renderer now waits ~15 connection attempts (≈30 s) in Electron before showing the simulator, and clears simulator alerts when the real bridge arrives. Previously a slow engine start produced demo alerts that looked live.
4. **Provenance at the number** — every obstacle carries `distance_provenance`; the HUD renders `1.9 m (SIM)`; risk reasons state non-measured provenance; a live camera with mock depth no longer *speaks* a fabricated distance (“Person ahead”, not “Person at 1 meter”).

Additionally found and fixed: a persisted 0.2.0 `detector:"none"` silently disabled all perception on webcam (migrated once via `configVersion`), and the packaged runtime was copied one directory too deep.

**Overlay acceptance is now measured, not assumed:** with a maximized white window behind the app, pixels inside the notch window’s margin read `(255,255,255)` while the panel read `(35,35,36)`, and the window carries `WS_EX_TOPMOST`.

Suite: **774 passed** (0.3.0 baseline 765). OAK-D stereo and calibrated distance remain unvalidated. Final classification: **C — Integrated, hardware validation pending** (see §29).

---

## 2. Actual initial repository state

| Item | Value |
|---|---|
| Branch / HEAD | `main` @ `3405ef3` (`docs: document detector selection…`) |
| Ahead of origin | 7 commits |
| Working tree | clean except untracked `.agents/` (previous agent notes; left untouched) |
| Version | 0.3.0 |
| Artifacts present | `SINA Setup 0.1.0/0.2.0/0.3.0.exe`, `SINA 0.1.0/0.2.0/0.3.0.exe` |
| Stale clone | `C:\Users\Norris\SINA-…` — **not touched** |

No reset, checkout, clean or revert was used.

## 3. Previous handoff recovered

Commits `3db606c`, `5d62b6f`, `f5ec130`, `3405ef3` all present. The prior report’s claims were re-verified: 765 tests, working webcam, ONNX 0.88 person detection, packaged engine, 0.3.0 artifacts. The claim “packaged app depends on external Python” was confirmed true and is what 0.4.0 fixes.

## 4. Root causes identified this session

| # | Defect | Evidence | Fix |
|---|---|---|---|
| 1 | CRITICAL driven by a *fabricated* distance | Mock table `("person","CENTER")=1.2`; `CRITICAL_DISTANCE_M=1.2`; ladder `d <= crit` | Provenance carried to the HUD/risk reasons; simulated distance not spoken on live runs; startup warning |
| 2 | Persisted `detector:"none"` | `sina-config.json` had `inputSource:"webcam", detector:"none"`; engine ran `--detector none` | `configVersion` migration → `auto` |
| 3 | Packaged runtime nested | `resources/python/python/python.exe` at first attempt | `extraResources.from` changed to `../.runtime/python` |
| 4 | Embedded runtime cannot import the engine | `ModuleNotFoundError: No module named 'app'` | `main.py` inserts its own directory on `sys.path` |
| 5 | Engine survives a force-killed app | prior session observed a surviving engine | `--parent-pid` watchdog |
| 6 | Simulator masquerades as live during slow start | capture showed demo scene + “91% coverage” while engine ran `--detector none` | 15 attempts before demo in Electron + alerts cleared on live |
| 7 | Repo hygiene scan tripped by vendored runtime | 5 numpy offenders | skip `.runtime`, `node_modules`, `release` |

## 5. Risk algorithm investigation

The ladder itself is **not** “detection ⇒ hazard”. For the observed live case:

```
distance usable?  yes (SIMULATED, allowed by ALLOW_SIMULATED_FOR_NAVIGATION)
TTC:              None — motion_state UNKNOWN, closing 0.0 m/s (gate requires APPROACHING and ≥0.1 m/s)
distance 1.2 m <= critical 1.2 m  -> CRITICAL
```

So CRITICAL came from a threshold boundary on a **mock** distance, not from confidence, track age, or person-ness. Verified properties:

- missing/invalid/stale distance → `UNAVAILABLE`, high-priority → **MEDIUM** (never silently LOW, never CRITICAL);
- TTC only with hysteresis-confirmed APPROACHING and rate ≥ 0.1 m/s;
- confidence never lowers risk;
- anti-flap: escalation immediate, de-escalation after 3 frames.

Changes made (no threshold weakened):

- every obstacle now carries `distance_provenance`, and the HUD prints `1.9 m (SIM)`;
- risk reasons append `distance provenance SIMULATED - not a calibrated measurement`;
- on a live source with mock depth the engine logs a warning and **does not speak** the distance;
- synthetic demos keep the spoken number (the scene is simulated and labelled).

Tests: existing 27 risk tests unchanged; added `tests/test_audio_provenance.py` (3 tests) proving speak/suppress behaviour.

## 6. Camera validation

Measured this session: USB webcam index 0 via DirectShow, 640×480×3, pipeline 19.7–20.7 FPS with ONNX CPU (camera itself ~30 FPS), fresh frames, clean release, camera free after shutdown (no process holding it).

## 7. Detector validation

ONNX `models/yolov8n.onnx` under the **bundled** runtime detected a person on a live frame and produced telemetry (`detector_model: onnx:yolov8n`). Both YOLO output layouts decode (unit tests). Motion detector verified on synthetic frames.

## 8. Motion detection

MOG2 background subtraction; outputs labelled `obstacle` (movement, not identity), confidence heuristic only. Not validated against camera shake/lighting change (documented limitation).

## 9. Tracking

Track ids stable across frames (`track_id: 1` in consecutive live telemetry), stale tracks expired by `MAX_MISSED_FRAMES`, detections without distance omitted from the obstacle list.

## 10. Depth and provenance

- mock → **SIMULATED** (default; the live test stayed SIMULATED even with real pixels)
- monocular → **ESTIMATED**, never MEASURED
- oak → MEASURED only with an available stereo stream; **no device, not exercised**
- coverage is the valid-pixel ratio (94%/90% observed from mock depth frames); `0.0` when no frame exists — never a fabricated 100%.

## 11. Telemetry

Live SSE frame (bundled runtime, real camera):

```json
{"detector_model":"onnx:yolov8n","camera_source":"webcam:0",
 "camera_provenance":"REAL","depth_provenance":"SIMULATED",
 "provenance":"SIMULATED","fps":20.2,
 "obstacles":[{"id":1,"label":"person","region":"CENTER","distance_m":1.2,
   "closing_mps":0.0,"track_id":1,"bbox":[12,45,626,479],
   "risk_level":"CRITICAL","distance_provenance":"SIMULATED"}]}
```

`/health` → `{"ok":true}`; `/telemetry` without bearer token → **401** (re-verified prior session, unchanged code path).

## 12. HUD integration

Captured from the packaged app: expanded panel shows live decision (“Move left”), obstacle list with `#1 person`, coverage, `depth: mock`, SIM provenance badge. After the 0.4.0 hook change, simulator alerts no longer persist into a live session.

## 13. Overlay visual testing — measured

Method: launch packaged app, open a maximized white window behind it, capture the notch window rect and sample pixels; inspect extended window styles.

| Check | Result |
|---|---|
| Window style | `WS_EX_TOPMOST` = **true**, visible = **true** |
| Transparent margin (pixel) | **(255,255,255)** — the white window behind shows through |
| HUD panel (pixel) | **(35,35,36)** — opaque glass renders |
| Desktop visible behind HUD | **yes** (pixel evidence, PNG preserved) |
| Always-on-top over another app | **yes** (white window maximized; HUD still visible) |
| Window size | 240×52 idle; **440×660 when a decision is active** (expanded panel) |
| Click-through | initial `WS_EX_TRANSPARENT=false` (interactive hover by design); toggle path inspected, **not exercised** |
| Drag, Alt+Tab, multi-monitor, DPI scaling, hide/show hotkey | **not tested** |

Screenshot viewer renders the captured PNG with black padding; the PNG’s own pixels are white — verified by decoding the file.

## 14. Python runtime distribution

**Option chosen: B (embedded distribution) + E fallback chain.**

- `scripts/prepare-runtime.ps1` downloads python-3.13.9-embed-amd64 once, enables `Lib\site-packages` in `._pth`, installs numpy 2.5.5 / opencv 5.1.0 / pyttsx3, and verifies imports. Idempotent, invoked by `npm run package|dist`.
- Runtime is gitignored (`.runtime/`, ~70 MB) but shipped in the installer.
- Resolution order: `SINA_PYTHON` → bundled `sina-engine.exe` → `resources/python/python.exe` → ancestor `.venv` → PATH.
- Why not PyInstaller: no PyInstaller in the environment; the embedded runtime reuses the exact tested packages with far less build risk.
- Verified: bundled python imports cv2/numpy and ran the engine; packaged app used it.

## 15. Engine lifecycle

Start → health poll → ready; restart on unexpected exit with a 3-per-minute cap; SIGINT then `taskkill /T /F` after 3 s. `before-quit`/`will-quit` cleanup plus the new watchdog.

## 16. Orphan process verification

| Scenario | Result |
|---|---|
| `taskkill /F` Electron main only (no `/T`) | engine processes **0** within 1 s, port 8765 closed |
| Normal tree close (`taskkill /T`) | 0 engine processes, port closed |
| Remaining `SINA.exe` | none |

## 17. Security

Loopback-only bridge, per-run bearer token, Host/Origin validation, CORS allow-list, control-patch schema, `contextIsolation: true`, `nodeIntegration: false`, `openExternal` restricted to http(s). No secrets in the repo; token not logged. Residual: the token is passed as `--telemetry-token` (visible to the same user via process list) — acceptable for a single-user desktop app, documented.

## 18. Performance

Measured: ~20 FPS end-to-end headless with ONNX CPU at 640×480; startup to healthy bridge < 20 s; engine exit ≤ 1 s after parent death. No micro-benchmarks re-run.

## 19. Test results

| Command | Result |
|---|---|
| `pytest -q` (final) | **774 passed, 16 subtests**, 23 s |
| `tsc --noEmit` | pass |
| Vite production build | pass |
| esbuild main/preload | pass |
| `npm run package` | pass |
| `npm run dist` | pass (see §21) |

Added: `tests/test_parent_watchdog.py` (6), `tests/test_audio_provenance.py` (3), telemetry provenance assertion, hygiene exclusions.

## 20. Integration results

Packaged app → bundled Python → packaged engine → webcam → ONNX → tracker → mock depth → risk → authenticated SSE → HUD. Observed live decisions and obstacle rows; sequence numbers advanced; fps ~20.

## 21. Installer results

| Artifact | Size (bytes) | Built |
|---|---|---|
| `frontend/release/SINA Setup 0.4.0.exe` | 166,524,850 | 11:30 |
| `frontend/release/SINA 0.4.0.exe` (portable) | 150,907,190 | 11:34 |
| `frontend/release/win-unpacked/SINA.exe` | ~190 MB | 11:29 |

0.1.0, 0.2.0 and 0.3.0 installer/portable artifacts are untouched. **Install / uninstall / upgrade were not executed** (would modify the user’s machine); installer UI, shortcuts and per-user install path are therefore **not verified**.

## 22. Portable build results

`SINA 0.4.0.exe` (150,907,190 bytes, 11:34) built and present. Launching the portable exe itself was **not exercised** (the unpacked build was).

## 23. Clean environment results

Not tested on a second machine. Evidence that it should work: the packaged app used `resources\python\python.exe` and needed no PATH/venv; the engine tree is self-contained apart from Windows system DLLs. A true clean-VM test remains outstanding.

## 24. Documentation changes

`README.md` (bundled runtime, resolution order, engine lifecycle), `models/README.md` (unchanged this round), `CHANGELOG.md` (0.4.0), this report, plus the `prepare-runtime.ps1` header.

## 25. Git changes and commit hashes

Local commits (not pushed) are listed in the final message / `git log`. Working tree left clean apart from `.agents/`.

## 26. Remaining defects

- Overlay window starts expanded whenever a decision is active (440×660). Intentional HUD behaviour, but it means a hazard immediately covers a large screen area.
- Click-through is interactive (not click-through) until the user locks it; `clickThroughOnIdle` is not applied at startup.
- The HUD still offers scenario buttons while a live webcam is streaming (harmless, confusing).
- `depth_coverage` uses the provider frame; with mock depth it reports a real ratio of synthetic data (labelled SIMULATED).
- Motion detector false positives under lighting change/camera shake are uncharacterised.

## 27. Known limitations

OAK-D stereo unvalidated; no calibrated metric distance; risk thresholds are development values; no safety certification; installer unsigned (SmartScreen); minimum Windows/VC++ runtime not characterised.

## 28. Manual tests still required

1. Run `SINA Setup 0.4.0.exe`: install, launch, uninstall, reinstall, upgrade over 0.3.0.
2. Launch `SINA 0.4.0.exe` (portable) directly.
3. Overlay: drag (if enabled), Alt+Tab, hide/show (`Ctrl+Shift+H`), click-through toggle (`Ctrl+Shift+X`), context selection, multi-monitor, 125%/150% scaling.
4. Clean Windows VM with no Python: install and confirm live webcam telemetry.
5. OAK-D stereo bring-up per README hardware section.

## 29. Final acceptance classification

**C. INTEGRATED — HARDWARE VALIDATION PENDING**

Why not D: the tested configuration (this machine, webcam, bundled runtime) passed end-to-end and the overlay’s transparency/topmost behaviour is now measured — but the installer install/uninstall flow, portable exe launch, clean-machine run, overlay interactions (drag/Alt+Tab/click-through/multi-monitor/scaling) and OAK-D stereo were not exercised. Claiming “release candidate, tested configuration” would overstate that gap.
