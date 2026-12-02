# SINA Windows User Guide

Applies to the preserved locally built **SINA 0.4.3 r2 engineering candidate**
for Windows x64, not the current newer source tree. This is not a public release
or a recommendation for distribution.

> **Availability:** The 0.4.3 r2 installer and portable executable are built
> and tested locally in the ignored `frontend/release/0.4.3/` directory, but have
> not been published or uploaded. The current public release (`v0.4.0`) has no
> attached binaries, so there is no public `.exe` download. This candidate
> embeds Electron 45.6.0 (Chromium 156.0.8078.114, Node.js 24.23.0). The
> dependency findings were remediated and both final npm audits report zero
> findings. A USB webcam and the native transparent overlay were accepted on
> one Windows 11 machine (single 1920×1200 display at 125% scaling). An OAK-D-S2
> is attached but links at USB 2.0, so stereo depth was not validated. The
> binaries remain unsigned, so this candidate is not ready for public
> distribution. See the
> [acceptance report](SINA_WEB_SIMULATOR_DOWNLOADS_AND_FINAL_ACCEPTANCE.md)
> and [candidate manifest](releases/SINA_0.4.3_RELEASE_MANIFEST.md).

SINA is a floating, transparent heads-up display that shows what the local
perception engine sees. It is an assistive development build, **not** a
certified mobility or safety device.

---

## 1. Install

The local 0.4.3 build produced these files. They are not public download links:

| File | Use |
|---|---|
| `frontend/release/0.4.3/SINA Setup 0.4.3.exe` | NSIS installer; per-user installation with Start-menu and desktop shortcuts. |
| `frontend/release/0.4.3/SINA 0.4.3.exe` | Portable launcher; runs without installing. |

Neither executable is code-signed. No SmartScreen reputation or antivirus
clearance is claimed. Only use a future public download from the official
release after its assets and hashes have been verified.

The package bundles Python 3.13, OpenCV, NumPy, and `pyttsx3`; no separate
Python installation is needed for the built-in synthetic scenario. The
0.4.3 package does **not** include ONNX model weights. A live USB webcam was
accepted end-to-end (ASUS FHD, 640×480 at ~31 fps, clean release), but
model-backed detection needs weights, and the attached OAK-D-S2 negotiates a
USB 2.0 link so stereo depth is refused and reported UNAVAILABLE. Neither of
those is accepted.

### Where files go

| What | Location |
|---|---|
| Program files | chosen install directory (default per-user) |
| Settings | `%LOCALAPPDATA%\SINA-Notch\sina-config.json` |
| Engine log | `%LOCALAPPDATA%\SINA-Notch\logs\engine.log` |

Settings and logs live outside the install directory, so reinstalling or
upgrading never deletes them.

## 2. Portable use

Run `SINA 0.4.3.exe` from any folder (paths with spaces are fine). The portable
build was launched from a path with spaces and then moved to a different
path-with-spaces and relaunched successfully. It keeps settings under
`%LOCALAPPDATA%\SINA-Notch`; installed and portable builds use the same
settings location for a given Windows account.

## 3. First launch

1. The HUD starts in its collapsed overlay state near the top of the primary
   display.
2. The default input is the `approaching_person` **synthetic** scenario with
   mock depth. The HUD's generated obstacles and decisions are labelled
   `SIMULATED`; they are not measurements or safety guidance.
3. The installed and portable builds were launched locally and produced
   renderer content and telemetry from the bundled Python runtime. Startup
   status can briefly read `starting` before the bridge reaches `healthy`.
4. No live camera is opened by the default synthetic configuration.

If the camera is missing or busy, the HUD reports the engine failure and the
reason is written to `engine.log`. Use the diagnostics panel's restart action
after freeing the camera.

## 4. Camera

- The preserved r2 package defaults to synthetic input, not a webcam.
- The Phase 14 Python source's webcam capture was exercised locally, but the
  preserved r2 binaries do not contain Phase 14 changes; packaged camera
  behavior must be re-accepted from a future build.
- Close other applications that hold the camera (Teams, Zoom, OBS) before
  launching.
- Camera access can be blocked by Windows privacy settings:
  *Settings → Privacy & security → Camera → Let desktop apps access your camera*.
- The synthetic scenarios in the HUD's **Scenario** section do not require a
  camera. Their values are explicitly simulated.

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
it does not block what is underneath. When a decision expands the panel,
controls become clickable automatically. The configuration and Electron API
were exercised in packaged smoke tests, but native desktop hit-testing was not
independently accepted. Toggle the idle lock with `Ctrl+Shift+X`; the choice
is saved.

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
| Engine failed to start | Check `%LOCALAPPDATA%\SINA-Notch\logs\engine.log` and Windows security notifications. |
| No camera detections | Camera capture itself works (verified with a USB webcam), but no ONNX weights are included in 0.4.3, so nothing model-based is detected. |
| No speech | Output device, mute state, and Windows speech voices. |
| HUD vanished | `Ctrl+Shift+H`. If it moved off-screen, it is re-clamped on the next display change or launch. |
| Port conflict | Another instance is already serving port 8765; SINA adopts it instead of starting a second engine. |

## 9. Uninstall

*Settings → Apps → SINA → Uninstall*, or run the uninstaller from the install
directory. The uninstaller stops the engine and removes program files and
shortcuts. Your settings and logs in `%LOCALAPPDATA%\SINA-Notch` are kept; delete
that folder manually to remove them.

## 10. Known limitations

- Installer is unsigned and has not been published.
- ONNX weights are not bundled; model-backed detection was not tested. Raw
  camera capture was tested and works.
- No calibrated metric distance; the OAK-D stereo path is unvalidated because
  the attached device links at USB 2.0 (`UsbSpeed.HIGH`), and USB 3.x is
  required for stereo. SINA reports depth `UNAVAILABLE` instead of guessing.
- Risk thresholds are development values; no safety certification.
- Overlay acceptance covers one 1920×1200 display at 125% scaling. The idle
  pill was visually reviewed over a real application window; multi-monitor
  movement, other DPI scalings, the expanded panels and the interactive
  installer wizard remain unverified.
- A disconnected webcam stops serving its last frame after 2 s; the live
  capture loop continues attempting recovery. The renderer withdraws stale
  decisions while telemetry is absent. Physical unplug/replug was not tested.
- The portable executable was tested from its original location and from a
  relocated path containing spaces; the installer was exercised silently, not
  through the interactive wizard.
