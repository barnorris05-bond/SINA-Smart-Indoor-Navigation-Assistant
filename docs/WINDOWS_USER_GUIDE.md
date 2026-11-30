# SINA Windows User Guide

Applies to **SINA 0.4.1** (Windows 10/11, x64).

SINA is a floating, transparent heads-up display that shows what the local
perception engine sees. It is an assistive development build, **not** a
certified mobility or safety device.

---

## 1. Install

Two equivalent options ship in `frontend/release/`:

| File | Use |
|---|---|
| `SINA Setup 0.4.1.exe` | Installs SINA, adds Start-menu and desktop shortcuts. |
| `SINA 0.4.1.exe` | Portable: runs without installing. |

The installer is **not code-signed**, so Windows SmartScreen may show
"Windows protected your PC". Choose *More info → Run anyway* only if you
obtained the file from a source you trust.

No Python, Visual C++ redistributable or model download is required — the
installer bundles its own Python 3.13 runtime, OpenCV/NumPy and the ONNX model.

### Where files go

| What | Location |
|---|---|
| Program files | chosen install directory (default per-user) |
| Settings | `%LOCALAPPDATA%\SINA-Notch\sina-config.json` |
| Engine log | `%LOCALAPPDATA%\SINA-Notch\logs\engine.log` |

Settings and logs live outside the install directory, so reinstalling or
upgrading never deletes them.

## 2. Portable use

Run `SINA 0.4.1.exe` from any folder (paths with spaces are fine). The portable
build unpacks to a temporary directory at each launch and keeps settings in the
same `%LOCALAPPDATA%\SINA-Notch` folder, so portable and installed builds share
configuration. Closing the app removes its processes; the temporary extraction
folder is managed by the portable launcher.

## 3. First launch

1. The HUD pill appears near the top of the primary display **without taking
   focus** from your current application.
2. It shows *Connecting to the SINA engine…*, then
   *Starting SINA — initializing camera and perception…*, then live telemetry.
3. First launch can take 20–40 s on a cold machine (Python start, ONNX model
   load, and one-time Windows speech-module generation). Later launches are
   faster.
4. Until a real frame arrives the HUD shows **no obstacle data**. It never
   shows simulated obstacles while a live engine is starting.

If the camera is missing or busy, the HUD reports the engine failure and the
reason is written to `engine.log`. Use the diagnostics panel's restart action
after freeing the camera.

## 4. Camera

- Default source is webcam index `0`, 640×480.
- Close other applications that hold the camera (Teams, Zoom, OBS) before
  launching.
- Camera access can be blocked by Windows privacy settings:
  *Settings → Privacy & security → Camera → Let desktop apps access your camera*.
- Without a camera, run the synthetic scenarios from the HUD's **Scenario**
  section (`approaching_person`, `corridor_clear`, …). These are explicitly
  simulated.

## 5. Using the HUD

### Collapsed pill
Shows the current decision (`CLEAR`, `CAUTION`, `STOP`, …), a connection dot,
and the mute state.

### Expanded panel
Shows the decision and its reason, per-region distances, the tracked obstacle
list with depth provenance, alerts, and scenario buttons.

### Keyboard shortcuts (global)

| Shortcut | Action |
|---|---|
| `Ctrl+Shift+Space` | Expand / collapse the HUD |
| `Ctrl+Shift+H` | Hide / show the HUD |
| `Ctrl+Shift+X` | Lock / unlock idle click-through |

While the HUD has focus: `Esc` collapses, `M` toggles mute.

### Click-through

`clickThroughOnIdle` (default **on**) makes the idle pill ignore the mouse so
it never blocks what is underneath — verified with real hit-testing, not just
configuration. When a decision expands the panel, controls become clickable
automatically. Toggle the idle lock with `Ctrl+Shift+X`; the choice is saved.

Because a locked idle pill ignores clicks, use `Ctrl+Shift+Space` (or unlock
first) to expand it.

### Moving the HUD

Drag the collapsed pill body. The position is saved
(`savedWindowPos`) and restored on the next launch, clamped to a currently
attached display. Expanding a hazard panel grows downward from the saved spot
and collapsing returns to it, so the HUD does not drift upward. `Recenter`
(available through the diagnostics/state controls) forgets the custom position
and returns the pill to the top centre of the primary display.

### Multi-monitor and scaling

The HUD is positioned in device-independent pixels and is clamped to the
work area of the display it overlaps, including displays placed left of or
above the primary monitor (negative coordinates). If a monitor is unplugged,
the HUD moves onto a remaining display instead of disappearing. Full
validation on physical multi-monitor and non-100% scaling setups is still
outstanding — see the acceptance report.

## 6. Audio

- Speech is generated with Windows SAPI via `pyttsx3`.
- Mute/unmute from the panel; `audioMuted` persists.
- On a **live** camera with the mock depth provider, the engine deliberately
  does **not** speak a distance ("Person ahead. Please stop."), because the
  number is not a measurement.
- Alerts are rate-limited and de-duplicated; escalation is immediate while
  de-escalation waits for a few stable frames.

## 7. Distance and provenance — read this

SINA labels where every distance comes from:

| Label | Meaning |
|---|---|
| `MEASURED` | From a real depth source (e.g. OAK-D stereo). **Not yet validated on hardware.** |
| `ESTIMATED` | Monocular estimate, not a metric measurement. |
| `SIMULATED` | Produced by the mock provider for development. |

The default build uses the **mock** provider, so live distances are
`SIMULATED` and the panel shows `(SIM)`. Treat them as placeholders that
exercise the risk pipeline, never as real clearance.

## 8. Troubleshooting

| Symptom | Check |
|---|---|
| HUD says "Connecting…" for a long time | First start is slow; wait ~40 s. Then read `engine.log`. |
| Engine failed to start | Camera in use, camera privacy setting, or antivirus blocking `resources\python\python.exe`. |
| No detections | `detector` must not be `none`; ONNX model present in `resources\engine\models`. |
| No speech | Output device, mute state, and Windows speech voices. |
| HUD vanished | `Ctrl+Shift+H`. If it moved off-screen, it is re-clamped on the next display change or launch. |
| Port conflict | Another instance is already serving port 8765; SINA adopts it instead of starting a second engine. |

## 9. Uninstall

*Settings → Apps → SINA → Uninstall*, or run the uninstaller from the install
directory. The uninstaller stops the engine and removes program files and
shortcuts. Your settings and logs in `%LOCALAPPDATA%\SINA-Notch` are kept; delete
that folder manually to remove them.

## 10. Known limitations

- Installer is unsigned.
- No calibrated metric distance; OAK-D stereo path unvalidated.
- Risk thresholds are development values; no safety certification.
- Physical multi-monitor, DPI-change, and portable-exe launch checks are
  documented in `docs/SINA_WINDOWS_DESKTOP_ACCEPTANCE_AND_RELEASE_FINALIZATION_REPORT.md`.
