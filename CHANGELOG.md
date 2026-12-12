# Changelog

All notable changes to the Smart Indoor Navigation Assistant (SINA) project will be documented in this file.

---

## Unreleased — Liquid Glass UI integration (2026-12-12)

### Added
- **Official Liquid Glass UI components** — the `liquid-glass` registry block
  (from `liquidglass.onemorethink.dev`) is installed into
  `frontend/src/components/liquid-glass/` with the shadcn CLI, together with
  `@ui-sdk/core` and `@ui-sdk/react` `0.1.0-beta.13`.
- **Tailwind CSS v4** — `tailwindcss` and `@tailwindcss/vite` `4.3.5`, wired
  through the Vite plugin and the new single stylesheet entry
  `frontend/src/styles/app.css`. No preflight takeover: the layer order is
  `theme, base, sina, components, utilities`, so SINA's 1,700 lines of HUD CSS
  keep their precedence and Tailwind utilities can style the glass components.
- **`frontend/components.json`** — shadcn configuration that keeps the existing
  `@/*` → `src/*` alias and component layout.
- **`docs/LIQUID_GLASS_UI_INTEGRATION.md`** — install, layer contract,
  transparency and WebGL rules, accessibility, performance, rollback.
- **`frontend/test/liquidGlass.test.mjs`** (`npm run test:liquid-glass`) — guards
  the installed files, the exports SINA imports, the cascade-layer order, the
  Electron transparency invariants, the explicit dark material, and the absence
  of Electron/Node imports in the glass components.

### Changed
- **HUD controls use the official glass components** — `GlassTabs` for the
  depth-provider switch, `GlassButton` for camera `Retry`, the `Help` link and
  `Restart Engine`, `GlassCard` for the spoken-alert feed. Click handlers,
  keyboard behaviour, accessible names and camera/telemetry state are
  unchanged. The notch capsule, decision pills and diagnostics keep their SINA
  styling.
- **Explicit dark material** — `<html class="dark">` and a `dark` custom
  variant, so the official components render their dark glass in both the
  desktop HUD and the browser simulator instead of following the OS theme.

### Fixed
- **Glass buttons had no keyboard focus indicator** — once the WebGL glass
  draws, the engine sets `[data-glass-ready]` and removes the host's
  `box-shadow`, which also removed the component's `focus-visible:ring-*`. The
  `Restart Engine` button was focusable but invisible to a keyboard user.
  `app.css` now draws a 2 px outline on `[data-glass-host]:focus-visible`, and
  the contract test fails if that rule is removed.
- **HUD blur disappeared in the production build** — the CSS minifier keeps
  only the last declaration of a prefixed/standard alias pair. With
  `backdrop-filter` written before `-webkit-backdrop-filter`, the built
  stylesheet kept only the prefixed property and Chromium reported
  `backdrop-filter: none` on `.notch-island-shell` (the previous packaged build
  reported `blur(24px) saturate(1.9)`). The prefixed declaration now comes
  first in the three affected rules, and the contract test fails if the order
  is reversed again.

### Not changed
- Electron window transparency, geometry, click-through and CSP; camera and
  telemetry services; Python engine; packaging targets. No SINA style rule was
  changed; `notch.css` only has the `backdrop-filter` declaration order fixed
  (see above).

---

## Unreleased — CI runtime maintenance and smoke-test identity check (2026-12-10)

### Fixed
- **GitHub Actions ran on the retired Node.js 20 runtime** — `actions/checkout@v4`,
  `actions/setup-python@v5`, `actions/setup-node@v4` and
  `actions/upload-artifact@v4` still declared `node20`, which the runner
  force-launches on Node.js 24 with a deprecation warning. Upgraded to
  `actions/checkout@v7`, `actions/setup-python@v7`, `actions/setup-node@v7`
  and `actions/upload-artifact@v6`, the stable majors that declare `node24`.
  Triggers, permissions, the Python 3.10/3.13 matrix, both audit gates, the
  caching inputs and every test step are unchanged.
- **Packaged smoke test could drive a foreign application** — the debugging
  port was derived only from the test process id, so an older SINA build that
  was already listening on that port answered the CDP requests and the
  assertions described the wrong app (`SINANotch/0.4.2`, Electron 34.5.8,
  which failed the packaged-CSP check). The test now takes the first free port
  and refuses any debug endpoint whose user agent is not
  `SINANotch/<packaged version>`.

---

## Unreleased — Browser simulator camera-state separation (2026-12-09)

### Fixed
- **Browser preview reported a dead camera bridge** — `useCameraStatus` opened a
  WebSocket to `127.0.0.1:8766` in every environment, including the browser
  simulator, which has no engine by design. The panel then showed
  “Camera offline”, “Camera status unavailable”, “Camera bridge offline” and
  “Live camera: UNKNOWN” beside synthetic frames. Browser mode now passes
  `{ enabled: false }` to the hook, reports a distinct `SIMULATED` state
  (“Simulator”, blue dot), suppresses the hardware banner and the pill alert
  dot, and opens no socket. Desktop behaviour is unchanged.
- **Camera diagnostics name the endpoint** — a desktop bridge outage now
  reports `127.0.0.1:8766` in the banner instead of only “bridge offline”.

### Tests
- `test:camera-diagnostics` grew from 9 to 12 cases: browser-mode descriptor,
  desktop-outage descriptor, and source guards that the banner and pill alert
  stay suppressed in browser mode.

---

## Unreleased — Final remediation and push readiness (2026-12-09)

### Fixed
- **Custom telemetry port made the HUD show simulated data (critical)** — the
  Electron document CSP pinned `connect-src` to ports 8765/8766, so any
  configured `telemetryPort` was blocked. The renderer then fell back to its
  in-browser simulator while the camera chip still read the real bridge, and the
  expanded panel labelled live webcam frames `camera SIMULATED`. CSP now uses
  the configured telemetry port.
- **Camera chip showed “Camera offline” for several seconds after startup** —
  the camera WebSocket applied its 16 s drop-out backoff to the very first
  connection attempt, before the engine's bridge was listening. The backoff is
  now capped at 2 s until the first status arrives.
- **`closeApp()` never acknowledged** — the `notch:close` handler called
  `app.quit()` before returning, so the renderer's invoke promise was stranded
  for the life of the request. It now replies first and quits on `setImmediate`.
- **Engine health check could await forever** — `checkHealth` relied on the
  socket `timeout` option and reused the global keep-alive agent, so a restart
  could wait on a pooled socket that no longer had a peer. Health checks now use
  `agent: false`, `Connection: close` and a hard 2.5 s deadline.
- **OAK provider fell back to simulated depth** — `provider_factory` returned
  `MockDepthProvider` when an OAK backend had no reachable CameraManager, which
  put SIMULATED distances next to a real camera. It now returns
  `NullDepthProvider` (UNAVAILABLE). Regression test added.
- **Stale release copy** — the web HUD said “SINA for Windows v0.4.3 is prepared
  locally”; it now names 0.4.4. `CameraStatusIndicator`'s header no longer claims
  it renders in the collapsed pill.

### Changed
- **Dependency advisory closed without a downgrade** — `overrides.glob` pinned
  to `14.0.9`, which satisfies `@electron/asar`'s `^14.0.2` range. `npm audit`
  now reports 0 vulnerabilities (was 10 moderate).
- **CI** — audits split into a production gate (`--omit=dev`, moderate) and an
  all-dependency high/critical gate instead of one moderate gate that failed on
  dev-only tooling; `npm run test:camera-diagnostics` added to the frontend job;
  `workflow_dispatch` trigger added.
- **Version consistency** — `pyproject.toml` now declares `0.4.4.dev1` to match
  the frontend `0.4.4-dev.1`.
- **Packaged smoke test** — `frontend/test/packagedSmoke.mjs` is now exposed as
  `npm run test:packaged-smoke`, polls the restart result instead of relying on
  CDP `awaitPromise` for an IPC promise, asserts the configured telemetry port
  is reachable from the renderer, and asserts `closeApp` acknowledges.

---

## Unreleased — Post-merge acceptance fixes (2026-12-05)

### Fixed
- **Expanded HUD camera state** — the diagnostics panel printed `camera_status`
  from the last telemetry frame, so it kept showing CONNECTED after the camera
  was stopped. Live state now comes from the camera IPC bridge through
  `frontend/src/services/cameraDiagnostics.ts` (`describeLiveCamera`), the same
  selector the compact chip uses; the capture-time state is shown separately as
  `Last frame HH:MM:SS · camera …`.
- **Shared staleness policy** — `CAMERA_STATUS_STALE_AFTER_MS` is exported from
  that module and consumed by `useCameraStatus`, so the chip and the expanded
  diagnostics cannot apply different rules. A silent bridge yields `UNKNOWN`,
  never a stale CONNECTED badge.
- **Packaging** — `extraResources` for `engine` and `python` now exclude
  `__pycache__/`, `*.pyc` and `*.pyo`; the previous build shipped 233 cache
  files inside the packaged engine.

---

## Unreleased — Windows Camera Compatibility (2026-12-03)

### Added
- **CameraSubsystem** (camera/subsystem.py) — unified camera entry point with
  AUTO/OAK_ONLY/USB_ONLY mode selection, auto-reconnect (5 s × 3 retries),
  and a 30-frame FPS sliding window. A disconnected or stalled camera returns
  no frame — the last image is never replayed into the perception pipeline.
- **USBCameraProvider** (camera/usb_provider.py) — threaded OpenCV capture
  for standard USB webcams; exposes get_rgb_frame() / get_depth_frame().
- **CameraDetector** (camera/detector.py) — enumerates available USB camera
  indices and reports oak_supported based on platform. No side-effects.
- **NullDepthProvider** (depth/null_provider.py) — always returns
  UNAVAILABLE depth status; wired automatically when the USB backend is active
  so the navigation pipeline never receives a spurious depth value.
- **CameraProviderProtocol** (camera/provider_protocol.py) — structural
  protocol used for type-checking camera backends.
- **CameraBridge** (ipc/bridge.py) — standard-library HTTP + WebSocket server
  (no aiohttp dependency) on 127.0.0.1:8766; REST endpoints
  /camera/start|stop|reset|select|mode and /status|/health; WebSocket channels
  /ws/frames|detections|status; loopback-origin CORS with Host/Origin guards.
  Does not touch the existing telemetry bridge on port 8765.
- **TypeScript types** (`frontend/src/types/camera.ts`) — CameraState,
  CameraStatus, CameraBackend, DepthStatus, and wire protocol types.
- **useCameraStatus hook** (rontend/src/hooks/useCameraStatus.ts) —
  subscribes to ws://127.0.0.1:8766/ws/status with exponential backoff reconnect.
- **CameraStatusIndicator** (rontend/src/components/CameraStatusIndicator.tsx)
  — colour-coded dot + backend label inside the HUD pill.
- **CameraPermissionBanner** (rontend/src/components/CameraPermissionBanner.tsx)
  — dismissible guidance banner for DISCONNECTED/ERROR states with Retry and Help.
- **CSP update** (rontend/electron/main.ts) — onHeadersReceived adds
  connect-src entries for ws://127.0.0.1:8766 and http://127.0.0.1:8766
  while keeping all other external connections blocked.
- **Configuration examples**: config/examples/windows-usb-webcam.py,
  config/examples/linux-oak-d.py, config/examples/macos-usb-webcam.py.
- **Scripts**: scripts/benchmark_usb_camera.py, scripts/start-windows.bat.
- **Documentation**: docs/camera-setup.md, docs/windows-installation.md,
  docs/troubleshooting.md, docs/developer-camera-api.md, docs/gui-overview.md.
- **Hardware tests** (marked pytest.mark.hardware):
  `tests/hardware/test_usb_camera_live.py` (5 tests, NOT TESTED without hardware),
  `tests/hardware/test_oak_regression.py` (6 tests, NOT TESTED without hardware).
- **requirements-windows.txt** — opencv-python, numpy, pyttsx3 for source
  checkouts on Windows (the packaged app ships its own runtime).
- **Camera unit and integration tests** covering detector, USB provider,
  subsystem, backend fallback, Windows privacy reporting, fault recovery, OAK
  compatibility, and RGB navigation with null depth (full suite: 952 passed, 16 subtests).

### Changed
- depth/provider_factory.py — now accepts CameraSubsystem via duck-typing
  (hasattr(obj, "active_backend")); no Union change required.
- config/camera.py — adds CameraMode enum (AUTO/OAK_ONLY/USB_ONLY) and
  USB_DEVICE_INDEX constant (default 0).

### Fixed
- **The offline test suite no longer requires DepthAI.**
  camera/camera_manager.py, camera/rgb.py and camera/depth.py imported
  `depthai` at module scope, so collecting the camera tests failed with
  `ModuleNotFoundError` on any host without the OAK-D extras - including the
  Windows CI runners, which install requirements-dev.txt only. The import is
  now optional: importing the module stays side-effect free, and selecting the
  OAK-D backend without DepthAI raises an actionable `RuntimeError`. A
  subprocess test in tests/integration/test_oak_compatibility.py locks the
  contract in, so a locally installed DepthAI can no longer mask it.

### Preserved
- camera/camera_manager.py, camera/stereo_pipeline.py, and all existing
  OAK-D depth providers are unchanged.
- Telemetry bridge on port 8765 is unchanged.

### Changed — Windows device compatibility acceptance (2026-12-03)
- **Backend fallback is frame-verified.** Each capture backend must deliver a
  frame before it is accepted; a handle that opens but stays silent is released
  and the next backend is tried. Measured case: a camera held by another MSMF
  app now streams through DirectShow instead of being reported as
  `UNSUPPORTED_RESOLUTION`.
- **Capture backend is reported**, not assumed: `/status` exposes
  `backend_name`, `resolution`, `negotiated_fps`, `backend_attempts` and
  `last_frame_at`.
- **Windows privacy switches are read as evidence** (`camera/windows_permissions.py`
  reads the machine, user and desktop-app values). The values are not treated
  as proof of enforcement: denial is reported only when capture also fails.
- **HUD**: the connection badge's tooltip names the capture backend and
  negotiated mode; the permission banner gains a **Camera settings** button that
  opens `ms-settings:privacy-webcam` through a fixed-destination IPC channel.
- **Packaging**: `ipc/` is now included in the packaged engine resources (the
  packaged engine previously failed with `ModuleNotFoundError: ipc`).

### Verified on hardware
- ASUS FHD webcam, Windows 11 build 26300: MSMF and DSHOW both stream
  640×360 @30; 3,000-frame live run at 21–27 fps end-to-end, no dropped frames.
- Permission denial (real Settings switch): enumeration still lists the camera,
  both backends fail to open with `E_ACCESSDENIED`, the engine reports
  `PERMISSION_DENIED`, and the HUD shows the Settings guidance; recovery after
  access is restored needs only Retry, not a restart.
- Packaged `0.4.4-dev.0` (`frontend/release/development`): the HUD attached to
  the bundled engine, reported `CAP_MSMF` 640×360 with a live USB camera, and
  the collapsed liquid-glass pill stayed non-obstructive; closing the app left
  no engine process and freed ports 8765/8766.
- Not tested: OAK-D Lite on Windows, a second physical USB webcam, USB unplug.

---
## Unreleased â€” Phase 14 source and final software QA (2026-12-02)

### Fixed
- `--detector auto` no longer selects the tracked, unverified YOLO checkpoint
  implicitly; live/recorded inputs use the motion heuristic unless an explicit
  local model path is supplied.
- Webcam stream labels expose only scheme, host, and port, not URL credentials,
  paths, or query tokens.
- Desktop packaging excludes model weight files; separate optional vision
  dependencies allow recorded-video detection without requiring DepthAI.

### Added
- Hardware-free Windows CI for the supported Python matrix, frontend/Electron
  build and tests, and npm dependency audits.
- Regression coverage for model-selection defaults and webcam URL redaction.

The preserved 0.4.3 r2 binaries are unchanged and do not contain this source
state. This entry is development history, not a release claim.

---
## - 2026-12-02 (0.4.3 revision 2: OAK-D on hardware, camera loss, honest depth banner)

### Fixed
- **Stereo no longer loops forever on a USB 2.0 link.** An OAK-D-S2 is attached to this
  machine and boots, but enumerates as `UsbSpeed.HIGH`; `main.py --provider oak` used to build
  the stereo branch anyway, then spin on `X_LINK_ERROR` reconnects and device crash dumps until
  killed (observed: 90 s, exit 124). `camera/usb_link.py` plus a fail-closed pre-flight in
  `CameraManager._initialize_depth_stream` now refuse the stereo branch unless the link is
  confirmed `SUPER`/`SUPER_PLUS`. The same command now exits 0 immediately and reports
  `stereo DEPTH UNAVAILABLE: DEPTH_DISABLED` with `distance provenance: UNAVAILABLE=1`.
- **A lost webcam stops being served instead of replaying its last frame.** `read()` returned
  the newest image regardless of age, so a stalled or unplugged camera kept feeding the
  pipeline identical pixels â€” and the renderer's staleness check keys on arriving frames, so
  old perception looked live. After `STALL_AFTER_S = 2.0` the stream ends; a brief interruption
  is still recovered by the capture thread, with exactly one capture thread (tested).
- **The startup banner no longer overstates depth provenance.** `--provider monocular` printed
  "MEASURED stereo"; it now prints ESTIMATED, and an OAK run without flowing depth prints
  `stereo DEPTH UNAVAILABLE: <status>`. MEASURED appears only when depth is actually available.

### Verified
- OAK-D-S2 (`184430102190ED0F00`, RVC2, IMX214 + 2Ã— OV7251) detected and booted with DepthAI
  3.7.1; the project diagnostic fails its USB 3.x gate, so **depth remains unvalidated** and no
  measurement is claimed.
- Native HUD visually reviewed from a live screen capture: dark liquid-glass pill over a real
  application window, no opaque/white rectangle, no clipping, transparent to the rounded edge.
- Rebuilt `0.4.3-final-candidate-2026-12-02-r2`: installer 186,744,498 B
  `5CA20FEEâ€¦727CF5C13`, portable 168,443,160 B `29F120A4â€¦B8143E28`; previous candidates archived.
- 785 pytest + 16 subtests, 383 unittest, compileall, typecheck, security 5/5, geometry 9/9,
  simulator 3/3, backend 3/3, npm audits 0/0, packaged smoke on original, relocated and
  installed builds. DPI tested at 125% only; multi-monitor and the interactive wizard remain
  untested; binaries remain unsigned.

---

## - 2026-12-02 (0.4.3 final hardware, overlay and security acceptance)

### Fixed
- **Webcam frames are now timestamped when captured, not when read**: the capture thread holds a
  single latest frame, so a stalled camera kept serving the same image while `read()` stamped it
  with the current time. That made a frozen feed look fresh and advanced the pipeline clock
  (`SinaPipeline.process` calls `clock.set(frame.timestamp)`) with no new pixels. `Frame.timestamp`
  now comes from the capture thread, and 60 reads of a live camera yield only the frames actually
  captured (39 distinct timestamps in the acceptance run). Two regression tests added.
- **IPC sender rejection is now independently tested**: the guard moved out of `main.ts` into
  `isTrustedIpcSender()` (`frontend/electron/securityPolicy.ts`), which throws for a foreign
  `WebContents`, a subframe, a navigated frame, a destroyed window, a missing baseline or a
  malformed frame. Security tests went from 3 to 5; behaviour is unchanged.

### Verified
- Physical webcam: ASUS FHD, index 0, 640Ã—480 at 31.31 fps, clean release, no thread or handle
  leak; `main.py --webcam 0 --provider mock --max-frames 30` exited 0 with SIMULATED distances.
- Native overlay: frameless, layered, topmost, transparent, no focus theft, settles to 300Ã—65 px
  (240Ã—52 DIP at 125%), transparent root, no horizontal overflow, zero orphan processes.
- Packaged security negatives: inline and remote scripts blocked by CSP, untrusted navigation
  blocked, `window.open` denied, preload exposes no generic IPC.
- Installer (silent, spaced path), portable (original and relocated) and uninstall all pass;
  user data preserved.
- 776 pytest + 16 subtests, 379 unittest, compileall, typecheck, build, npm audits 0/0.
- OAK-D remains blocked (no device); no code-signing certificate is present, so the binaries are
  still unsigned. See `docs/SINA_0.4.3_FINAL_HARDWARE_AND_RELEASE_ACCEPTANCE.md`.

---

## - 2026-12-01 (Renderer build restored for hosted deployments)

### Fixed
- **`npm run build:renderer` no longer existed in the released 0.4.2 manifest (critical)**: the
  0.4.2 release commit (`95831f5`) dropped `scripts`, `devDependencies` and the electron-builder
  `build` block from `frontend/package.json` while bumping the version, so every fresh install â€”
  including Vercel's Production build â€” failed with `npm error Missing script: "build:renderer"`.
  The full manifest is restored at version 0.4.2 (lockfile was never changed and remains in sync),
  and `engines.node` now states the Node floor the build needs.
- **Vercel installs are reproducible**: `vercel.json` installs with `npm ci` instead of
  `npm install`, so a manifest/lockfile mismatch fails the build loudly instead of silently
  installing a partial dependency set.

### Docs
- `docs/VERCEL_RENDERER_BUILD_RECOVERY_AND_FINAL_REVIEW.md`: root cause, reproduction, fixes,
  verification results, Vercel settings and remaining limitations.

---

## - 2026-11-30 (Electron HUD acceptance: live telemetry repaired)

### Fixed
- **The HUD could never attach to the engine (critical)**: `useBackendTelemetry` and `postControl`
  passed `targetAddressSpace: 'loopback'`, which Chromium rejects (`'loopback'` is not an
  `IPAddressSpace` member). Every telemetry fetch threw before leaving the renderer, so a
  healthy engine on `127.0.0.1:8765` showed up as `Standalone demo`. The hint is gone; the
  loopback request is made without it.
- **A crashed engine was never restarted (critical)**: `EngineSupervisor.handleUnexpectedExit`
  parked the state at `starting` before retrying, and `start()` treats `starting` as "launch
  already in flight" and returns early. The engine stayed dead while the HUD reported
  "starting". The retry now runs from `stopped`, and a recovered engine clears `lastError`.
- **Renderer opened overlapping SSE retry chains**: each bridge-config change started another
  `connectFetchStream` loop, so failures accumulated and the demo fallback appeared while a
  healthy bridge was reachable. A generation guard now keeps exactly one stream loop.
- **The expanded window swallowed desktop clicks**: the window was hardcoded 660/820 px while
  the panel rendered ~620 px, leaving an invisible 40 px input-catching strip. The window
  height is now measured from the rendered panel (ResizeObserver + settle pass).
- **HUD polish**: diagnostics no longer show a negative "ms ago"; obstacle rows keep
  `2.42 m (SIM)` on one line instead of wrapping.

### Added
- `docs/SINA_ELECTRON_HUD_VISUAL_ACCEPTANCE_AND_INTEGRATION_REPORT.md` and the Electron
  renderer screenshots plus `acceptance-log.json` under `docs/evidence/electron-hud/`.
- **0.4.2 Windows release candidate**: `frontend/release/SINA Setup 0.4.2.exe` (NSIS, 158.8 MB),
  `frontend/release/SINA 0.4.2.exe` (portable, 143.9 MB) and `win-unpacked/`, built from this
  commit. The 0.4.1 artifacts are untouched. Install -> launch -> live telemetry -> clean exit ->
  uninstall was executed successfully on the build machine.

---

## - 2026-11-30 (Complete System Integration, Engine Lifecycle Supervision & Windows Installer Release)
### Added
- **Python Engine Supervisor (`engineSupervisor.ts`)**: Built-in process manager for Electron desktop mode. Automatically discovers Python runtime (virtual environment, system interpreter, or bundled binary), launches the SINA backend headless pipeline with cryptographically secure session tokens, verifies bridge health via `/health`, monitors process state, and guarantees clean termination (zero orphaned processes or locked camera handles).
- **Central Desktop Configuration Manager (`configManager.ts`)**: Manages desktop preferences (camera selection, resolution, depth provider, scenario, audio mute, window positioning, always-on-top, auto-start) persisted in `%LOCALAPPDATA%/SINA-Notch/sina-config.json`.
- **Dynamic Bridge Authentication Injection (`backendApi.ts`)**: Securely synchronizes dynamic loopback tokens and ports from Electron to the renderer via IPC without exposing secrets in logs or public web environments.
- **HUD Engine Supervisor Controls (`StateIndicator.tsx`)**: Added real-time engine health, supervisor PID status, and one-click restart controls to the HUD diagnostics panel.
- **Windows Packaging & Installers**: Configured `electron-builder` producing:
  - `frontend/release/SINA Setup 0.1.0.exe` (90.5 MB NSIS installer with desktop/start-menu shortcuts and uninstaller)
  - `frontend/release/SINA 0.1.0.exe` (82.2 MB portable single-file executable)
  - `frontend/release/win-unpacked/` (unpacked directory distribution)

---

## - 2026-11-29 (Ambient Liquid Glass HUD Restoration & Transparent Desktop Overlay)
### Fixed
- **Web Canvas Transparency Root Cause**: Resolved blank white canvas on Vercel deployment caused by `background: transparent !important` inheriting default browser canvas `#ffffff`. Separated platform contexts: browser sessions now load an ambient spatial obsidian environment (`#07080a` with liquid-glass mesh highlights), while Electron desktop sessions retain 100% native OS desktop transparency.
- **Web Initial State & Layout Stretch**: Eliminated collapsed 48px initial idle state in web browser mode. Web deployment now boots into active expanded HUD preview (`state = 'listening'`) with responsive container constraints (`max-width: 440px`), rendering the full spatial assistant (VoiceOrb, audio Waveform, 3-lane radar, obstacle telemetry, scenario chips, and diagnostics).
- **Electron Click-Through & Event Hijacking**: Fixed collapsed notch capsule ignoring mouse clicks due to unconditional `setIgnoreMouseEvents(true, true)`. Implemented pointer-enter / pointer-leave hit-testing and a deliberate click-through lock toggle (`Ctrl+Shift+X`), ensuring the compact HUD is always interactive on hover while allowing click-through to underlying windows when idle.

### Added
- **Desktop Window Repositioning & Drag Bar**: Added `-webkit-app-region: drag` to the notch capsule header in Electron desktop mode with `no-drag` on all interactive buttons and chips. Updated IPC window resize handler to maintain horizontal screen centering when dragged across monitors.
- **Global Desktop Overlay Hotkeys**: Registered `CommandOrControl+Shift+Space` (toggle wake/expand), `CommandOrControl+Shift+H` (toggle hide/show overlay), and `CommandOrControl+Shift+X` (toggle click-through lock).
- **Web Ambient Presentation Shell**: Added glassmorphism top navbar with live/simulator connection badge, capsule/full HUD toggles, spatial earcon audio mute/unmute, and ambient showcase card explaining perception architecture and CLI desktop launch commands.
- **Desktop Window Controls**: Added IPC minimize and recenter handlers, plus dedicated Minimize and Quit buttons in `StateIndicator.tsx`.
- **Root Vercel Deployment Configuration (`vercel.json`)**: Added root-level Vercel SPA configuration delegating build to `frontend/dist` with wildcard rewrite rules.

---

## - 2026-11-29 (Waves 0-6: Production Hardening, Monocular Depth, Perception & Web Audio)
### Added
- **Webcam & Smartphone IP Stream (`camera/webcam.py`)**: `WebcamFrameSource` supports USB webcam device indices (`0`, `1`) and IP camera stream URLs (`http://...`, `rtsp://...`) with a daemon capture thread and atomic latest-frame buffer. Added CLI `--webcam`.
- **Monocular Metric Depth Provider (`depth/monocular_provider.py`)**: `MonocularDepthProvider` implements the `DepthProvider` interface producing `DistanceProvenance.ESTIMATED` values with lazy-imported `transformers`/`torch`/`PIL`, injectable predictor callable, and metric scale sidecar (`calibration/monocular_scale.json`).
- **Foreground MAD Fusion & Looming TTC**: `DistanceFusion` inner-core ROI sampling with percentile anchor ($d_{P35}$) and range-scaled MAD outlier rejection. `MotionEstimator` includes 1D adaptive depth Kalman filter and bounding box looming scale-expansion TTC ($h/\dot{h}$), stamping `fused_ttc_s`.
- **Fast-Path STOP Bypass**: Single-frame emergency STOP bypass in `TemporalNavigator` for critical TTC / imminent collisions.
- **Range-Proportional Safety Margins**: `RiskEstimator` scales warn/stop distance thresholds for `ESTIMATED` monocular depth by $\times 1.25 + 0.20\text{ m}$ ($\times 1.40 + 0.20\text{ m}$ uncalibrated).
- **Security & DNS-Rebind Protection**: Hardened `app/telemetry_bridge.py` with origin allowlist, `Host` header loopback/configured validation against DNS rebinding, and `--telemetry-token` / `SINA_BRIDGE_TOKEN` bearer auth.
- **Fail-Safe Link Loss Handling**: `useBackendTelemetry.ts` transitions from live stream drop directly to `STALE` mode indefinitely until reconnect, freezing the last frame and withdrawing active decision (`Waiting / Stale`), never falling back silently to simulated demo frames.
- **Vercel & Browser Deployment**: Added `frontend/vercel.json` SPA configuration and `frontend/.env.example`. Added `useWakeLock` Screen Wake Lock hook, `AriaAnnouncer` accessible live region, and `useSpatialAudio` earcon-first stereo-panned sound + haptics.
- **Test Suite**: 753 offline `pytest` tests pass (+12 new tests), 375 `unittest` tests pass, TypeScript typecheck and frontend production build pass with zero errors.

---

## - 2026-11-29 (Notch HUD frontend + loopback telemetry bridge)
### Added
- **`frontend/`** (29 files): Electron + React + TypeScript + Vite floating "dynamic notch" HUD â€” morphing capsule, liquid wake overlay, voice orb, waveform, click-through Electron shell, CSS token layer, and a built-in demo simulator so the UI runs with no backend at all.
- **`app/telemetry_bridge.py`**: stdlib-only loopback HTTP server â€” `GET /telemetry` (Server-Sent Events, one JSON frame per `data:` line), `GET /health`, `POST /control`. `build_frame()` validates every field against the contract and raises `ValueError` rather than letting bad data reach the UI; each subscriber has a bounded queue that drops the oldest frame so `publish()` can never stall the pipeline.
- **`app/telemetry.py`**: `TelemetryPublisher` maps one `FrameResult` to one telemetry frame (decision, reason, obstacles with fused distance and closing rate, depth coverage, provenance, latest announcement as `alert`) and owns the bridge. Controls from the UI are queued on the HTTP thread and applied on the pipeline thread at the start of the next frame â€” scenario switches, audio mute, and a logged no-op for `depth_provider`, which is fixed per process.
- **`--telemetry-port PORT`**: opt-in flag, off by default, refuses `--replay`/`--video`/`--image-dir`/`--camera` because the frame contract is defined in terms of the five built-in scenarios.
- **`SyntheticSource.switch_to(scenario)`**: swaps the playing scenario, folding the consumed frame index into the start timestamp so the clock never runs backwards under the MotionEstimator.
- **`tests/test_telemetry_wiring.py`** (19 tests): frame mapping, region/distance edge cases, alert selection, mute and scenario controls, monotonic clock across a switch, HTTP stream/control/health, CLI validation, and one end-to-end headless run that serves frames and leaves the port closed on exit.
- **`tests/test_telemetry_bridge.py`** (16 tests): wire contract, clamping, invalid-value rejection, SSE delivery, control validation and CORS preflight.
- **`INTEGRATION.md`**: frame contract, control semantics, frontend connection behaviour and test coverage.

### Changed
- `README.md` and `commands.txt` document the optional notch HUD; `.gitignore` covers `frontend/node_modules/`, `frontend/dist/` and `frontend/dist-electron/`.
- Offline suite total: **738 pytest checks** (16 subtests), up from 703.

### Notes
- The bridge binds `127.0.0.1` only, is standard library only, and is never started unless `--telemetry-port` is passed.
- The Electron window and the browser preview were not reviewed in this environment (no display); the Python side is covered by tests and the frontend by `npm run typecheck` / `npm run build`.

---

## - 2026-11-29 (Sprint D: Documentation, packaging & hygiene â€” hardware still parked)
### Added
- **`README.md` rewritten** as the project's real documentation: overview, ASCII + Mermaid end-to-end architecture (FrameSource + DepthProvider -> Vision & Fusion -> TemporalNavigator & Risk -> Audio & HUD -> Evaluation), stage-responsibility table, offline quickstart (Windows PowerShell + bash), the 5 synthetic scenarios with their golden behaviour, a complete CLI flag table (incl. `--record`, `--export-dir`), HUD panel reference, recording/analyse/replay workflow, the calibration & measurement contract, hardware deployment guide and an explicit limitations section.
- **`requirements.txt` split** into core offline runtime (`numpy`, `opencv-python`, optional-at-runtime `pyttsx3`), `requirements-oak.txt` (`-r requirements.txt` + `depthai==3.7.1`, `ultralytics>=8.3`) and `requirements-dev.txt` (`pytest`, `pytest-cov`). Importing hardware/ML packages is no longer implied by a plain install.
- **`pyproject.toml`**: setuptools metadata, `requires-python >=3.10`, MIT license reference, package list and optional-dependency groups (`speech`, `oak`, `dev`). pytest configuration remains in `pytest.ini` (which takes precedence); the choice is documented in both files so there is no second, silently-ignored marker registry.
- **`models/README.md` expanded**: weights resolution order (absolute -> project root -> `models/` -> cwd), custom-weight workflow, and why the synthetic path never needs YOLO.
- **`tests/hardware/README.md`**: what each probe does, why the directory is uncollectable, and the exact `python -m tests.hardware.probe_*` invocation.
- **`LICENSE`** populated with the MIT license (Copyright (c) 2026 Norris Richard Bar).
- **`commands.txt` rewritten** with cross-platform copy-pasteable commands for setup, runs, HUD export, record/analyse/replay, tests and hardware probes.

### Changed
- `README.md` no longer advertises audio, depth, tracking and GUI as "planned": all four are implemented and covered by the offline suite.

### Notes
- Documentation states plainly that the OAK-D path is unvalidated (no USB 3.x available), that the HUD window was never reviewed on a monitor, and that every threshold in `config/` is a development value.

---

## - 2026-11-29 (Sprint C: Navigation, calibration & evaluation hardening â€” hardware still parked)
### Added
- **`pytest.ini`**: `testpaths = tests`, registered `hardware` marker, `addopts = -m "not hardware" -ra`. Test discovery is now declarative instead of a hand-maintained allow-list.
- **`tests/conftest.py` rewritten**: the `COLLECTABLE` allow-list is gone. `pytest_ignore_collect` now refuses to collect `tests/hardware/` *before import*, which is the only safe option: those modules call `dai.Device()` / flip `ENABLE_STEREO_HARDWARE` at import time, and pytest imports a module before a `-m` deselection can apply.
- **`tests/hardware/` created** (30 probes): all `inspect_*.py`, `simple_*.py`, `recover_device.py`, `usb_stereo_probe.py` and the 16 hardware `test_*.py` scripts, renamed `probe_*.py` so `python -m unittest discover` (pattern `test*.py`) cannot import them either. Each module declares `pytestmark = pytest.mark.hardware`.
- **`app/recording.py`**: `SessionRecorder` wires `MeasurementRecorder` + `EventLogger` into the run and writes `PATH.jsonl` (MeasurementRecords) beside `PATH.events.jsonl` (per-frame trace) - kept separate because `evaluation.analysis` rejects a records file containing non-record lines. The measurements file is created up front so a run with no detections still leaves a valid empty dataset.
- **`SinaPipeline(recorder=...)`**: duck-typed per-frame `capture(frame_id, timestamp, detections, decision)` hook; `--record PATH.jsonl` plumbed through `RunPlan`.
- **`evaluation/replay_cli.py` + `python -m evaluation replay`**: `--input PATH.events.jsonl` replays a recording, `--scenario NAME` re-runs a built-in scenario through the real pipeline, and passing both asserts determinism frame by frame (`MATCH` exit 0 / `MISMATCH` exit 1 naming the first divergence).
- **`tests/test_recording_roundtrip.py`** (22 tests): record -> `load_jsonl_records` -> `evaluation analyze` -> `evaluation replay`, provenance survives the round trip, ground truth stays `None`, quiet mode prints nothing, clear-scenario empty dataset, determinism match/mismatch and clean errors.
- **`tests/test_golden_trace.py`** (25 tests): pinned stabilized sequences over the real RiskEstimator -> DistanceNavigator -> TemporalNavigator -> AudioManager chain - `approaching_person` CONTINUE x43 -> SLOW_DOWN x18 -> STOP x29 (STOP terminal, no flapping, escalation immediate), `corridor_clear` CONTINUE only, `crossing_chair` MOVE_RIGHT -> SLOW_DOWN -> MOVE_LEFT with no STOP, `mixed` STOP relaxing to a single trailing CONTINUE after the de-escalation window, announcement cooldowns, and run-to-run determinism.

### Changed
- `python -m unittest discover -s tests -t .` is now safe offline: 374 tests, zero hardware imports.
- Offline suite total: **702 pytest checks** (16 subtests), up from 631.

### Notes
- Hardware probes were not executed (no USB 3.x device). They are retained verbatim apart from the rename and the marker.

---

## - 2026-11-29 (Sprint B: OpenCV HUD & synthetic demo â€” hardware still parked)
### Added
- **`gui/` HUD package** (was a 0-byte `__init__.py`):
  - `gui/theme.py` - BGR palette, risk-level -> display-tier mapping (`SAFE` / `CAUTION` / `CRITICAL`), provenance colours, and NumPy-only `blend` / `fill` / `clamp_box` compositing (no OpenCV import).
  - `gui/panels.py` - the five panels: corridor lanes, object overlays, decision banner, telemetry/depth-health, alert feed. Receives the cv2 module rather than importing it; every panel clamps geometry and degrades gracefully down to ~240x180.
  - `gui/hud.py` - `HudState` / `HudObject` / `HudAlert` / `HudContext` plus **`render_hud(frame, state)`**, a pure function: copies the frame, draws, returns it. No window, no clock, no pipeline access. OpenCV is imported lazily inside it, so a headless run still imports no cv2.
  - `gui/__init__.py` - public API exports.
- **HUD overlays**: LEFT/CENTER/RIGHT lane guides; risk-coloured boxes with `#track label`, fused distance (m), closing rate (m/s) and an explicit **provenance badge** (`MEASURED` / `SIMULATED` / `UNAVAILABLE` / `STALE`); high-contrast command banner with decision reason and pending-confirmation counter (`hold 2/3` parsed from the TemporalNavigator hold reasons); telemetry panel (provider, depth coverage, depth state, fps, source, frame index); scrolling feed of the last 5 announcements.
- **`app/display.py` rewritten**: `hud_state_from_result()` resolves a `FrameResult` into a `HudState` (pure), `OpenCvDisplay` renders the HUD and keeps `q`/`Esc` handling, and the new `ImageExportDisplay` writes HUD-rendered PNGs headlessly. `Display.configure(HudContext)` passes provider/source/audio facts without changing the runner signature.
- **`--export-dir DIR`**: render the exact same HUD to `frame_000000.png` without a display server.
- **`tests/test_gui_hud.py`** (31 tests + 16 subtests): output shape and `uint8` dtype preserved, input frame never mutated (non-destructive copy), visible pixel change, grayscale promotion, rejection of non-uint8 input, empty vs multi-hazard scenes, all four provenance badges, all five commands, alert-feed truncation and ordering, odd/degenerate resolutions (1x1, 3x7, 53x37, 1920x1080), off-frame boxes clipped, hold-counter rendering, and the FrameResult -> HudState resolution.

### Changed
- `python main.py --visualize` now shows the full HUD instead of the minimal overlay (boxes, regions, FPS, action/reason, provenance counts).

### Notes
- Offline suite total: **662 pytest checks** (16 subtests), up from 631.
- NOT REVIEWED VISUALLY: the window itself was never observed on a monitor (no display server in the development environment). Layout is covered structurally/pixel-wise by tests and by exported PNGs.

---

## - 2026-11-28 (Sprint A: Core Pipeline & CLI polish â€” hardware still parked)
### Added
- **`main.py` is now a thin CLI** over `app/` (`app/cli.py`, `app/pipeline.py`, `app/runner.py`, `app/display.py`). Flags: `--provider mock|oak`, `--scenario NAME` / `--replay FILE.json` / `--video PATH` / `--image-dir DIR` / `--camera`, `--list-scenarios`, `--detector auto|yolo|truth|none`, `--weights`, `--mock-mode`, `--headless` / `--visualize`, `--no-audio`, `--loop`, `--max-frames`, `--quiet`. Default run is fully offline (synthetic scenario + mock depth); hardware is only touched with `--camera` or `--provider oak`. Exit code 2 + one-line error for bad input (no tracebacks).
- **`SinaPipeline`** (`app/pipeline.py`): the per-frame chain extracted from `main.py` (same component order as `evaluation/replay.py`), unit-testable and source-agnostic.
- **`FrameSource` abstraction** in `camera/device.py` (formerly a 0-byte stub): `OakFrameSource` (lazy DepthAI), `VideoFileSource`, `ImageDirSource` (lazy OpenCV, natural filename order, deterministic timestamps), plus `SyntheticSource`. Importing the module never imports DepthAI/OpenCV.
- **Synthetic scene generator** (`simulation/`): deterministic, NumPy-only scenarios (`corridor_clear`, `approaching_person`, `crossing_chair`, `static_hazards`, `mixed`) with moving boxes, a perspective depth gradient, approaching hazards and JSON scenario files. `TruthDetector` / `NullDetector` stand in for YOLO; `SyntheticDepthProvider` measures the synthetic depth map through the real `depth/validity.measure_region` and is always SIMULATED.
- **Audio backends** (`audio/backends.py`): `Pyttsx3Backend` (SAPI5) and log-only `ConsoleBackend`; `Speaker` falls back to log-only automatically when no TTS engine can be opened; `build_audio_manager("tts"|"console"|"off")`; `AudioManager.recent` / `announcement_count` for HUD alert logs.
- **`depth.provider_factory.build_provider()`**: explicit provider construction (the mock <-> OAK swap point); existing config-driven functions unchanged.
- **`CameraManager(enable_stereo=None)`**: stereo gate can be set per instance (config default unchanged), so `--provider oak` needs no config edit.
- **Tests (+79, all hardware-free):** `test_frame_sources`, `test_app_pipeline`, `test_cli`, `test_audio_backends`, `test_repo_hygiene`, `test_sprint4_logic`.

### Changed
- `vision/yolo_detector.py`: Ultralytics imported lazily; weights resolved against the project root (then `models/`), not the cwd; overridable with `--weights`.
- The old "camera failed -> loop over black frames" fallback in `main.py` is removed; a failed OAK start is now an explicit error (exit 2).
- `camera/pipeline_builder.py`, `camera/stereo_pipeline.py` moved to `camera/legacy/` (only the hardware probe scripts use them; `tests/test_depth_only.py` import updated).
- `test_sprint4_logic.py` moved from the repo root to `tests/`, converted to assertions, and fixed for Python 3.10 (nested same-quote f-strings).

### Removed
- `camera/pipeline.py` (0-byte, unreferenced).

### Notes
- `--record` and recorded-session replay are Sprint C; `--replay` in Sprint A loads a synthetic scenario JSON.
- The live window is a minimal overlay (boxes, regions, FPS, action/reason, provenance counts); the full HUD is Sprint B.
- NOT VALIDATED: the OpenCV window, video/image decoding with real OpenCV, YOLO inference and real pyttsx3 speech were not exercised in the development sandbox (no OpenCV/PyTorch/TTS installed); they are covered only through fakes. Hardware untouched.

---

## - 2026-11-30 (0.4.1: overlay interaction fixes, position persistence, installer/portable acceptance)
### Fixed
- **Idle click-through was never applied**: `clickThroughOnIdle` was persisted but only the renderer decided, so an idle HUD intercepted desktop clicks. Electron main now owns the state, applies it before the window is shown, and the renderer mirrors it; `Ctrl+Shift+X` persists the choice. Verified by hit-testing (`WindowFromPoint`) rather than by reading config.
- **Position was lost on every launch and drifted on expand**: `savedWindowPos` was written but never read, and exiting the fullscreen wake overlay restored using the *fullscreen* bounds, clamping the anchor to the screen origin. Restores now use a snapshot taken before any fullscreen overlay, and expand/collapse grow from a stable anchor instead of re-centering on the transient panel.
- **The HUD stole focus at startup** and on second-instance activation. The window is created hidden and shown with `showInactive()`, so the foreground app keeps focus.
- **Multi-monitor**: placement and the fullscreen wake overlay now clamp to the display that actually contains the window, context selection covers the union of all displays (including negative coordinates), and unplugging/resolution changes re-clamp instead of re-centering.
- **Renderer crash left an invisible app** owning the camera bridge; `render-process-gone` now quits so the engine stop path runs.
- **IPC hardening**: window sizes and config patches are validated (`sanitizeConfigPatch`), so a renderer cannot persist unexpected keys or sizes.
- Collapsed pill is 240Ã—52 natively to match the renderer, removing an 8 px shift after restore.

### Added
- `frontend/electron/windowGeometry.ts` and 9 `node --test` cases covering negative coordinates, unplugged displays, edge clamping, work-area offsets and size clamping.
- Honest startup copy driven by engine state: starting / connecting / crashed / stale / simulator.
- `docs/WINDOWS_USER_GUIDE.md`.

### Verified
- Silent install into a path containing spaces, launch from the Start-menu shortcut, bundled interpreter + model present, `/health` ok, clean close (0 processes, port closed), silent uninstall removed files and shortcuts while keeping settings.
- Portable `SINA 0.4.1.exe` from a path with spaces: bundled engine, health ok, clean close, temp extraction removed.
- Bundled runtime imports numpy 2.5.5 / cv2 5.1.0 with `PATH=C:\Windows\System32;C:\Windows` and no `PYTHONPATH`.
- 774 pytest + 9 geometry tests, `tsc --noEmit`, Vite and esbuild builds pass.

---

## - 2026-11-30 (0.4.0: bundled Python runtime, orphan watchdog, provenance in speech/HUD, overlay acceptance)
### Added
- **Bundled Python runtime** (`scripts/prepare-runtime.ps1`, `.runtime/`, packaged as `resources/python/`): python.org embeddable 3.13.9 + numpy/opencv/pyttsx3, resolved ahead of any system Python. The packaged desktop app now starts its engine on a machine with no Python installed; `npm run dist`/`package` prepare it automatically.
- **Parent-death watchdog** (`utils/parent_watchdog.py`, `--parent-pid`): the engine exits within ~2 s when Electron dies without cleanup. Verified by `taskkill /F` on the Electron main only â†’ 0 engine processes, port closed.
- **Per-obstacle `distance_provenance`** in telemetry + HUD (`1.9 m (SIM)`), so a displayed distance always states whether it was measured, estimated or simulated.
- **Config migration** (`configVersion`): 0.2.0's persisted `detector:"none"` + webcam silently disabled all perception; it now migrates to `auto` once.
- **Preload diagnostics** in main: `preload-error` and a `typeof window.electronAPI` probe are logged.
- **Tests**: parent watchdog, audio provenance policy (simulated distances are not spoken on live runs), and repo-hygiene exclusions for `.runtime`.

### Changed
- **Speech honesty**: on a live source with mock depth the engine no longer speaks the fabricated distance (â€œPerson aheadâ€, not â€œPerson at 1 meterâ€); synthetic demos keep the number. A startup warning states that live+mock distances are SIMULATED.
- **Risk reasons** state the distance provenance whenever it is not MEASURED.
- **Simulator teardown**: when the renderer reaches the real bridge it clears simulator alerts, and in Electron it waits ~15 connection attempts before ever showing the simulator, so engine startup is not mistaken for a crash.
- **`main.py`** inserts its own directory on `sys.path` (required by isolated embedded runtimes).
- Electron version 0.4.0; 0.1.0â€“0.3.0 artifacts preserved.

### Verified
- 774/774 hardware-free pytest suite; `tsc --noEmit` + Vite + esbuild pass.
- Packaged app launched from `win-unpacked`: supervisor used `resources\python\python.exe`, `/health` ok, live webcam + ONNX telemetry.
- **Overlay acceptance (pixels, not assumption)**: with a maximized white window behind the app, the notchâ€™s transparent margin sampled `(255,255,255)` while the panel sampled `(35,35,36)`; window is `WS_EX_TOPMOST`, `visible=true`. Transparency and always-on-top are therefore measured, not inferred.
- OAK-D stereo and calibrated distance remain unvalidated.

---

## - 2026-11-30 (Phase 9 completion: ONNX + motion detectors, live webcam, telemetry repair, 0.3.0)
### Added
- **`vision/onnx_detector.py`** â€” YOLOv8/YOLO11 inference via OpenCV DNN (no PyTorch/Ultralytics). Model resolution (`--weights`, project root, `models/`), confidence threshold 0.35, NMS 0.45, COCO labels, bounds clamping, and decoding for **both** output layouts `(1, 84, 8400)` and `(1, 8400, 84)` incl. batch-dimension-less exports. Non-finite rows are dropped; a non-YOLO output shape raises instead of returning silent empty detections.
- **`vision/motion_detector.py`** â€” MOG2 background subtraction with morphological cleanup, minimum area and minimum extent filters; reports `obstacle` regions only (movement, not identity).
- **Detector selection** (`app/cli.py`): `--detector auto|onnx|yolo|motion|truth|none`. `auto` = `truth` for synthetic input, otherwise ONNX (model present) â†’ YOLO (`ultralytics` importable) â†’ motion. An explicit `--detector onnx` with no model is a clean exit-2 CLI error, not a first-frame crash.
- **Resilient webcam** (`camera/webcam.py`): DirectShow on Windows, measured EMA FPS, frame freshness (`is_stale`), consecutive-failure reset and automatic reconnect, clean release on close.
- **Telemetry detail**: per-obstacle `track_id`, `bbox`, `ttc_s`, `risk_level`; frame-level `camera_provenance`, `detector_provenance`, `depth_provenance`, `tracking_provenance`, `risk_provenance`, `fps`, `camera_source`, `detector_model`.
- **`tests/test_detectors_offline.py`** â€” hardware-free decode tests for all three YOLO layouts, malformed output, non-finite/empty output, and motion detection on synthetic frames.

### Changed
- **Provenance honesty** (`app/telemetry.py`): the root badge follows the depth provider exactly, so a live camera with mock depth is **SIMULATED** and is never promoted by real pixels. Depth `coverage` is `0.0` when there is no depth image â€” the previous constant `1.0` fallback falsely reported full coverage.
- **Telemetry detector id** is a short stable label (`onnx:yolov8n`, `motion`, `truth`) instead of a Python class name.
- **`engineSupervisor`** no longer probes a developer-specific `~/Projects/...` path; resolution uses `SINA_ROOT`, packaged `resources/engine`, app paths, cwd and a companion `.venv`.
- **Packaging** includes `models/**/*` in extra resources; version bumped to **0.3.0** so the 0.2.0 installers are preserved.

### Verified
- 765/765 hardware-free pytest suite (751 pre-existing + 14 detector/CLI/telemetry tests added/reworked).
- Frontend `tsc --noEmit` + Vite production build + Electron main/preload bundles pass.
- **Real-hardware run**: USB webcam at 640Ã—480 (~30 fps) through ONNX `yolov8n.onnx` detected a person (0.88 conf), tracked as id 1, risk CRITICAL, published over authenticated SSE (`track_id`, `bbox`, `risk_level` present; `camera_provenance=REAL`, `depth_provenance=SIMULATED`). `/health` 200; `/telemetry` 401 without the bearer token.
- SIMULATION-VALIDATED for distance/risk calibration and safety. **No metric distance claim is made for a webcam**; OAK-D stereo remains hardware-blocked.

---

## - 2026-09-14 (Phase 12: Physical Measurement Contract & Calibration Readiness â€” hardware parked)
### Added
- **`calibration/contract.py`** â€” the measured-observation contract: `check_observation()` issues explicit VALID / STALE / UNAVAILABLE / INVALID verdicts with reasons (finite + strictly positive distance; six-value provenance taxonomy; UNAVAILABLE/STALE labels can never carry a value; finite non-negative timestamp; future timestamps INVALID; staleness window default mirroring `MEASUREMENT_STALE_S`); `calibration_eligibility()` gates fit input to usable-value + independent-ground-truth pairs with per-record exclusion reasons; `accept_dataset()` separates INVALID-AUDIT-STATE (overlap / unknown provenance / unfrozen protocol â†’ `DatasetAcceptanceError`) from INVALID-FOR-FIT (stale / unavailable / missing truth / invalid numerics â†’ reported, never silently dropped) with an optional EXPERIMENT-TARGET coverage gate; `provenance_invariant_report()` machine-checks invariants Aâ€“G; `software_calibration_readiness()` exercises the ten software capabilities in-memory and reports the two gates explicitly separate (SOFTWARE readiness PASS â‰  hardware validation).
- **`measurement_quality_summary()`** (`evaluation/reporting.py`): deterministic counts per provenance, valid/invalid split, truth coverage, calibrated-label counts â€” MEASURED and SIMULATED accuracy never combined into a physical-accuracy claim.
- **Fit hardening** (`calibration/models.py`): non-finite (nan/inf) values are now explicitly rejected by `_fit_rows` in addition to the usability gate (inf > 0 previously slipped into the least-squares fit; found and fixed by the Phase 12 contract tests).
- **`tests/test_measurement_contract.py`**: 67 hardware-free tests â€” all provenance invariants Aâ€“G, stale boundary (exactly-within VALID / exactly-beyond STALE), future/non-finite timestamps, zero/negative/non-finite distances, provider-contract modes via `ScriptedDepthProvider`, DistanceFusion contract for every provenance state (incl. stale value withheld and OLD-timestamp demotion), calibration-provenance derivation, raw-record immutability (incl. deep snapshot across fit/diagnostics/report/manifest/rehydrate), eligibility exclusions, planned-target vs independent truth, split-leakage rejection, provenance survival through JSON + manifest round-trips, full-pipeline provenance flow (provider â†’ fusion â†’ record â†’ capture â†’ derived â†’ calibration â†’ report), quality summary, software readiness PASS with hardware gate BLOCKED, and SIMULATED-never-relabeled structural proofs.

### Verified
- 552/552 hardware-free pytest suite (485 pre-existing + 67 contract). Contract benchmark (10k records): check_observation â‰ˆ 0.36 Âµs/record, eligibility 4.3 ms, quality summary 1.4 ms, accept_dataset 3.0 ms.
- SOFTWARE-VALIDATED / SIMULATION-VALIDATED only. **Software calibration readiness: PASS. OAK-D hardware checkpoint (Phase 9 Checkpoint A): BLOCKED. Hardware untouched** â€” actual stereo measurement, USB 3.x, physical accuracy, real-world calibration, environmental robustness, generalization, and safety remain NOT VALIDATED.

---

## - 2026-09-14 (Phase 11: Synthetic End-to-End Calibration Campaign â€” hardware parked)
### Added
- **`calibration/campaign.py`** â€” deterministic synthetic end-to-end campaign over the REAL Phase 10 capture protocol: known generating model `predicted = ground_truth Ã— 1.10 + 0.08 + jitter(frame_id)` (pure arithmetic, no RNG), 3 sim_* scenes Ã— 6 experiment targets Ã— 2 repetitions (36 virtual slots), planned ABORT/resume slot (superseded attempt preserved with sentinel records + distinct observation identities, excluded from datasets; resumed attempt enters exactly once), one INCOMPLETE capture (stays UNASSIGNED + visible, carries a deliberately injected outlier), one untruthed slot (ground truth stays `None`, never 0), target vs ground truth kept distinct (2.00 m vs 2.01/2.02/2.03 m), raw records byte-stable through truth attachment/fit/freeze/report, protocol-level immutable CALIBRATION/VALIDATION split, baseline-first metrics, candidate fit on calibration data ONLY, FrozenCalibrationModel â†’ validation metrics, coverage acceptance over both splits, dataset freeze, deterministic report + Markdown rendering.
- **Acceptance gates** (`AcceptanceGate`, `coverage_acceptance`) derived from MEASURED metrics only: split disjoint, baseline validation MAE > 0, calibrated MAE < baseline, calibrated RMSE < baseline, calibrated MAE within documented tolerance, EXPERIMENT-TARGET coverage complete in both splits. A deliberately wrong model (identity on biased data) is rejected; a zero-improvement fixture honestly fails the baseline-positive gate. No "calibration always passes" flag.
- **Manifest round-trip hardening** (`calibration/capture.py`, `calibration/protocol.py`): rehydration now restores the serialized ground-truth audit AND persisted derived counts (`record_count_audit` / `missing_truth_audit`) so audit copies preserve what each capture held; `missing_truth()` reports the audit value on rehydrated captures instead of fabricating 0; rehydrated protocols remain FROZEN.
- **`tests/test_synthetic_calibration_campaign.py`**: 41 hardware-free tests â€” determinism, virtual-slot completeness, capture lifecycle, abort preserved/resumed/superseded/excluded, incomplete stays incomplete, missing truth None, target â‰  truth, raw immutability, split disjointness, overlap rejection, fit-isolation (perturbed validation data cannot alter fitted parameters), baseline/calibrated metrics, validation improvement + tolerance, fitted-parameter recovery of the known bias, coverage enforcement, repeatability/outlier diagnostics, manifest round-trip + frozen immutability + post-freeze rejection, report determinism, acceptance pass/fail, no-physical-claims guard, and the AST no-navigation-imports guard.

### Verified
- 485/485 hardware-free pytest suite (444 pre-existing + 41 campaign). Canonical campaign (~30 ms end-to-end): affine selected; baseline validation MAE 0.3003 m â†’ calibrated 0.0019 m (99.4% improvement); fitted inverse (0.909165, âˆ’0.072874) vs theoretical (0.909091, âˆ’0.072727); scaled 144-slot campaign 30.6 ms (verify_split 2.3 ms, manifest 2.2 ms, manifest JSON 6.9 ms/147 KiB).
- SOFTWARE-VALIDATED / SIMULATION-VALIDATED only. **Real OAK-D hardware validation remains blocked (Phase 9 Checkpoint A); synthetic success does not validate physical distance accuracy, calibration generalization, system behavior, or safety.**

---

## - 2026-09-14 (Phase 10 Data-Collection Protocol: Controlled Capture + Experiment Manifests â€” hardware parked)
### Added
- **Capture state machine** (`calibration/capture.py`): one `Capture` per planned (target distance, repetition) slot with a deterministic lifecycle â€” `PLANNED â†’ ACTIVE â†’ {COMPLETED | INCOMPLETE | ABORTED}` (+ `PLANNED â†’ ABORTED`); terminal states immutable, invalid transitions raise `CaptureStateError`, data/truth attachment outside ACTIVE raises `CaptureNotActiveError`. A documented completeness rule (â‰¥ min observations, known identity, project-vocabulary provenance, finite timestamps) routes rule failures to **INCOMPLETE** â€” kept and visible, never silently discarded; ground truth is deliberately not required for capture completion. Raw `MeasurementRecord`s are stored verbatim and never mutated: truth application happens in a regenerated DERIVED view (`derived_records()`), so raw and derived layers stay separate. `attach_ground_truth()` audits every attachment (`GroundTruthEntry`: identity, value, operator source/note, and uncertainty **only when explicitly supplied**) and rejects non-positive truth; missing truth stays `None`, never 0. Target distance (plan) and ground truth (observed reference) remain distinct fields, never merged.
- **Experiment protocol** (`calibration/protocol.py`): `ExperimentProtocol` drives the plan over one or more scenes â€” virtual planned slots (scene Ã— target Ã— repetition; a slot with no attempt is PLANNED), append-only capture-attempt log, **resume-after-abort** creating a new numbered attempt (the aborted attempt is preserved untouched; only the LATEST terminal attempt feeds a dataset), explicit per-slot **CALIBRATION/VALIDATION assignment** (immutable â€” re-assignment to the other role rejected; terminal captures only; `UNASSIGNED` reported), `verify_split()` reusing `assert_disjoint` (overlap fails loudly, nothing auto-resolved), **dataset freeze** (`freeze()` â†’ `ProtocolFrozenError` on any further mutation; idempotent), honest **completion report** (planned/completed/incomplete/aborted slots, exact missing-observation and missing-ground-truth counts, resumed slots, assignment coverage â€” `fully_complete` stays `False` while anything is missing), and a deterministic **manifest** (`sina-capture-manifest/1`: plan, scenes, per-capture lifecycle + truth audit, assignment table; `from_manifest()` rehydrates as a FROZEN audit copy; environment fields stay `None` unless operator-supplied). Reuses `MeasurementRecord`, `ExperimentSession`, `TargetDistancePlan`, and the Phase 10-preparation experiment layer verbatim â€” no duplicated models; an AST-level test enforces no navigation imports.
- **`tests/test_capture_protocol.py`**: 46 hardware-free tests, all fixtures SIMULATED (`sim_*` scenes) â€” happy path, invalid/terminal/no-op transitions, records-require-ACTIVE, interrupted â‰  completed, completeness rule (no-records/bad-provenance/min-observations â†’ INCOMPLETE), plan integration and out-of-plan rejection, repetition recoverability, raw preservation under truth attachment, audit entries incl. never-invented uncertainty, non-positive truth rejection, missing truth stays None, target vs ground-truth separation, terminal-only + immutable assignment, disjoint split verification, overlap rejection, abort/resume (aborted attempt preserved, cannot start over completed/active/incomplete), freeze blocking all four mutation paths (idempotent, reads still work), frozen-calibration workflow over protocol datasets, honest completion (empty/partial/missing-truth/aborted/resumed), manifest determinism + unknown-metadata-stays-None + frozen round trip, and the AST source guard.

### Verified
- 444/444 hardware-free pytest suite (398 pre-existing + 46 capture protocol). 160-slot synthetic benchmark: full capture run â‰ˆ 2.8 ms, verify_split â‰ˆ 2.3 ms, completion â‰ˆ 3.5 ms, manifest â‰ˆ 1.7 ms, to_json â‰ˆ 5.9 ms (189 KB), from_manifest < 1 ms.
- SOFTWARE-VALIDATED / SIMULATION-VALIDATED only. **Real OAK-D capture remains blocked pending Phase 9 hardware validation**; no measurement, calibration-generalization, system, or safety claims.

---

## - 2026-09-14 (Phase 10 Preparation: Calibration Experiment Framework â€” hardware parked)
### Added
- **`calibration/` package** â€” the gated ground-truth dataset + calibration experiment framework, consuming `MeasurementRecord` verbatim (no duplicate representation) and `evaluation.metrics` math (no duplicated formulas):
  - `session.py`: `ExperimentSession` metadata (device, DepthAI version, resolutions, FPS, scene, lighting, surfaces, operator notes) â€” every field optional, unknown values stay `None`, unknown fields rejected on deserialize. No invented metadata.
  - `plan.py`: `TargetDistancePlan` â€” deterministic capture schedule of experiment target distances Ã— repetitions. Targets are labeled EXPERIMENT TARGETS, never navigation/safety thresholds; an AST-level test enforces the package imports nothing from `navigation`.
  - `coverage.py`: distance/scene/label/track coverage; requested targets reported SEPARATELY from observed ground truth (nominal placement â‰  truth); availability/invalid-rate breakdown by distance, label, scene, and provenance, reusing `is_valid_record`.
  - `diagnostics.py`: repeatability per target/label/scene (groups below `min_samples` flagged `insufficient` with no statistics); descriptive outlier report (distributions, largest errors, per-bin/per-label means â€” listing only); `filter_outliers()` fully auditable (rule, counts, before/after MAE; raw data never mutated, never silently applied).
  - `models.py`: minimal deterministic calibration interface â€” `IdentityCalibration` (the uncalibrated baseline) and `AffineCalibration` (closed-form least squares; no ML). `fit()` enforces minimum-sample coverage loudly (`CalibrationError`, Â§12) and returns a `FrozenCalibrationModel` exposing transform only â€” the validation stage is structurally unable to refit (Â§20). Fitted transforms map provenance to explicit `MEASURED_CALIBRATED`/`SIMULATED_CALIBRATED` labels (never back to `MEASURED`); `compare_candidates()` selects by lowest MAE on CALIBRATION data only (tie â†’ fewer parameters â†’ first registered), with validation data structurally absent from selection (Â§19).
  - `experiment.py`: `CalibrationExperiment.run()` â€” assert_disjoint BEFORE fitting (overlap fails loudly, no records removed); raw baseline metrics computed and reported FIRST and ALWAYS (Â§10); `CalibratedObservation` preserves raw AND calibrated values + provenances side by side (Â§8); inputs never mutated; fully deterministic.
  - `reporting.py`: deterministic 16-section JSON experiment report (calibration performance and validation performance as separate, labeled sections) + Markdown renderer consuming structured results only.
- **`tests/test_calibration_framework.py`**: 55 hardware-free tests, all fixtures SIMULATED (`sim_*` scenes) â€” session round-trips/rejections, plan validation, coverage vs requested targets, per-dimension availability, repeatability with insufficient-group flagging, outlier listing + auditable filtering (incl. non-mutation), affine recovering a known synthetic bias (scale 1.1) exactly, identity winning the documented tie-break on unbiased data, loud insufficient-sample failures, frozen-model no-refit (AttributeError), disjointness-before-fitting (overlap raises), raw-record immutability through the experiment, identity-only run == baseline, per-run determinism, report sections/determinism/classification honesty, and the AST source guard against navigation imports.

### Verified
- 398/398 hardware-free pytest suite (343 pre-existing + 55 calibration). 9,984-record synthetic benchmark: fit+selection+evaluation â‰ˆ 92 ms, report â‰ˆ 36 ms, diagnostics â‰¤ 10 ms each; affine recovered the known simulated bias to MAE â‰ˆ 0 on held-out data (SIMULATION-VALIDATED only).
- SOFTWARE-VALIDATED / SIMULATION-VALIDATED only. **Real OAK-D measurement calibration remains blocked pending hardware validation** (Phase 9 Checkpoint A not performed); no distance accuracy, generalization, navigation, or safety claims.

---

## - 2026-09-14 (Offline Evaluation Analysis & Reporting â€” hardware parked)
### Added
- **Analysis layer** (`evaluation/analysis.py`): strict JSONL loading (malformed line â†’ `DatasetError` with line number, no silent partial reads), `validate_records()` triage into explicit invalid buckets (missing/non-positive ground truth, unavailable/stale/missing predictions, non-usable provenance with a value, unknown provenance â€” never silently zeroed), non-mutating provenance/scene/label/track filters, `dataset_summary` (totals, valid/invalid predictions, invalid rate, provenance counts, scenes, tracks, labels, frame/timestamp ranges), grouped metrics reusing `metrics.py` exclusively (provenance/label/scene groups â€” MEASURED and SIMULATED never mixed), error distributions and distance-bin analysis with clearly labeled **ANALYSIS BINS** (descriptive categories, no navigation thresholds imported â€” enforced by test).
- **Descriptive navigation/risk/temporal analysis** (`evaluation/navigation_analysis.py`): action counts, Aâ†’B transitions, action-change count, stable runs, STOP frames/runs, escalation counting; risk-level counts and per-object transitions, valid-TTC min/median; changes per frame, direction flips; `compare_datasets()` produces an explicitly labeled **DESCRIPTIVE COMPARISON** (no causal language in output â€” verified by test).
- **Report generation** (`evaluation/reporting.py`): `analyze_dataset()` orchestration, `build_report()` with explicit CALIBRATION/VALIDATION/UNSPECIFIED roles (never assumed to be validation data), `evaluate_pair()` asserting calibration/validation disjointness **before** evaluation (overlap fails loudly, records never silently removed), deterministic JSON report (no wall-clock fields), Markdown renderer consuming structured results (no duplicated logic), flat CSV summary.
- **CLI** (`evaluation/__main__.py`): `python -m evaluation analyze RECORDS.jsonl [--events ...] [--role ...] [--json/--markdown/--csv ...]` â€” validates input, prints a concise deterministic summary, exits 2 with actionable one-line errors (never tracebacks) on missing/malformed/empty input.
- **Record parsing** (`evaluation/record.py`): `MeasurementRecord.parse_json()` round-trip helper.
- **Test suite** (`tests/test_evaluation_analysis.py`): 59 hardware-free tests â€” loading round-trips and malformed-input line numbers, all invalid-triage reasons, dataset summary fields and empty dataset, filter semantics and unknown-filter errors, grouped-metric provenance separation, exact bucket math for error distributions, distance-bin reporting (including the `no_ground_truth` group), label/scene rows with explicit insufficient-data notes, navigation/risk/temporal statistics (transition consistency invariant, escalation counting, direction flips), no-causal-language check, report roles/determinism/limitations, pair evaluation with overlap rejection, markdown/CSV content, and full CLI behavior including exit codes.

### Verified
- 343/343 hardware-free pytest suite (284 pre-existing + 59 analysis). 10k-record synthetic benchmark: load â‰ˆ 120 ms, analysis â‰ˆ 80 ms, report build < 1 ms, JSON+CSV+MD writes â‰ˆ 4 ms.
- End-to-end smoke: replay output â†’ JSONL records + event trace â†’ CLI â†’ deterministic JSON/Markdown/CSV report (accuracy honestly `n/a` without ground truth; navigation summary descriptive).
- SIMULATION-VALIDATED / SOFTWARE-VALIDATED only. **Real OAK-D hardware validation remains blocked** (Phase 9 Checkpoint A not performed); nothing here claims hardware, measurement, system or safety validation.

---

## - 2026-09-14 (Offline Measurement & Evaluation Infrastructure â€” hardware parked)
### Added
- **Measurement record schema** (`evaluation/record.py`): one immutable `MeasurementRecord` per (frame, object) observation â€” scene_id, frame_id, timestamp, track_id, label, confidence, bbox, region, predicted_distance_m, distance_provenance, distance_source, ground_truth_distance_m â€” with JSONL round-trip, CSV form and strict deserialization (unknown provenance / bad bbox / newer schema rejected). Ground truth is a separate field and is never fabricated: missing truth stays `None`, never 0.
- **Distance accuracy metrics** (`evaluation/metrics.py`): MAE, RMSE, median/max absolute error, median relative error, p95 absolute error, invalid-measurement rate â€” computed ONLY over valid records (non-null, positive, usable provenance). Invalid measurements (None / UNAVAILABLE / STALE / non-positive) are excluded from accuracy and counted in `invalid_rate` â€” they never silently become zero errors. Provenance filtering (`evaluate(..., provenances=("MEASURED",))`) plus `validation_class()` labeling: SIMULATION-VALIDATED / MEASUREMENT-VALIDATED (per recorded provenance) / MIXED / NO USABLE MEASUREMENTS â€” mixing provenances is always visible, never silent.
- **Calibration/validation separation**: observation identity `(scene_id, frame_id, track_id)`; `check_overlap()` reports shared observations and shared scenes; `assert_disjoint()` RAISES on identical triples â€” tuning and validating on the same measurements is an error, not a warning.
- **Failure injection** (`evaluation/injection.py`): `ScriptedDepthProvider` scripts per-frame, per-label depth outcomes â€” UNAVAILABLE, SIMULATED, MEASURED-contract values (synthetic data for provenance-handling tests only), STALE (stream-quiet form), and OLD-timestamp (exercises fusion's demotion to STALE) â€” deterministic, beyond-script hold, pre-first-update clamp documented.
- **Offline replay** (`evaluation/replay.py`): `ReplayRunner` drives the REAL decision pipeline (DetectionManager â†’ ObjectTracker â†’ DistanceFusion â†’ MotionEstimator â†’ RiskEstimator â†’ TemporalNavigator) over scripted frames with a synthetic frame-rate clock â€” no OAK-D, no YOLO, no audio. Fully deterministic (same frames â†’ identical records/events/decisions); provenance copied verbatim from the real fusion stamping; temporal policy knobs exposed via `ReplayConfig`.
- **Live capture helper** (`evaluation/recorder.py`): `MeasurementRecorder` converts annotated pipeline frames into records + event trace, with `attach_truth()` joining manual ground truth by `(scene_id, frame_id, track_id)` â€” the Phase 10 measurement workflow, ready for real OAK-D sessions.
- **Structured event log** (`evaluation/event_log.py`): JSONL per-frame trace (action, reason, priority, per-object distance/provenance/motion/risk/TTC) â€” complements `utils.logger`, does not replace it.
- **File I/O** (`evaluation/report.py`): append-friendly JSONL read/write and JSON summaries; no database.
- **Documentation** (`docs/evaluation.md`): schema, provenance semantics, exact metric definitions, invalid-measurement policy, calibration/validation separation, and the gated future OAK-D workflow.
- **Test suite** (`tests/test_evaluation_infra.py`): 60 hardware-free tests â€” serialization/deserialization round-trips, missing-field/schema/provenance/bbox rejections, hand-computed metric values, empty and single-sample datasets, invalid-measurement accounting, provenance filtering and classification, overlap detection and assertion, scripted-injection contract, replay determinism, all milestone Â§12 failure scenarios through the real pipeline (unavailable/stale/old-timestamp depth, sudden jumps, SIMULATEDâ†”MEASURED and MEASUREDâ†’UNAVAILABLE transitions, disappearing/returning tracks, approaching/receding escalation, low-risk object cannot dilute a critical scene), recorder capture + truth joining, event-log fields, and file I/O round-trips.

### Changed
- `tests/conftest.py`: evaluation suite added to the pytest allow-list (also carries the pending Phase 9 provider-suite entry; that hardware probe file remains intentionally uncommitted until hardware validation).

### Verified
- 284/284 hardware-free pytest suite (224 pre-existing + 60 evaluation). Full replay of 60 frames Ã— 3 objects â€” all six layers plus recording â€” costs ~0.18 ms/frame (~0.27% of the 15 FPS budget); metrics/serialization are microseconds per record.
- `main.py` smoke test unchanged: clean no-device fallback, mock mode untouched (the evaluation package is not imported by the production path).
- SIMULATION-VALIDATED / SOFTWARE-VALIDATED only: the replay exercises real decision code on synthetic distances. **Phase 9 hardware checkpoint remains BLOCKED â€” no OAK-D device present; no hardware, measurement, system or safety validation is claimed.**

---

## - 2026-09-13 (Phase 8 â€” Temporal Navigation Stabilization)
### Added
- **TemporalNavigator** (`navigation/temporal_navigator.py`): stabilizing wrapper that composes (never replaces) DistanceNavigator â€” the candidate decision per frame is accepted, held, or confirmed before reaching audio. Answers "what should SINA do over time?"; does not recompute risk, re-track objects, or generate speech.
- **Total severity order** (no second hierarchy invented): `severity = max(action_floor, scene_max_risk)` where action floors are STOP=4, SLOW_DOWN/MOVE_*=2, CONTINUE=1 and scene risk reuses the Phase 7 `RiskLevel` ordering. Fixes a draft flaw where, with no risk data, a genuine lateral hazard (CONTINUE â†’ MOVE_LEFT) could be suppressed forever.
- **Scene risk is a MAX, not a mean**: one CRITICAL object makes the scene CRITICAL â€” a low-risk object can never dilute a high-risk one.
- **Scene-CRITICAL forces STOP** (`CRITICAL_RISK_FORCE_STOP`, development/test): a scene whose max annotated risk is CRITICAL produces STOP even when the distance-band candidate was weaker (fast approach just outside the STOP band). This is the point where risk annotation starts to influence navigation; RiskEstimator remains the sole classification authority.
- **Escalation is immediate**: any severity increase is displayed the frame it appears; every STOP candidate is force-accepted (`CRITICAL_OVERRIDE`) â€” a genuine hazard is never delayed by smoothing, including a new obstacle arriving while already stopped.
- **De-escalation requires persistence** (`DEESCALATION_CONFIRM_FRAMES`=3, aligned with the risk layer's anti-flap window so navigation never relaxes faster than its risk input): a lower-severity candidate must appear on 3 consecutive frames; the previous action is re-emitted meanwhile with an auditable "holding â€¦ pending de-escalation confirmation (k/N)" reason. One noisy low frame can never erase a confirmed STOP; a hazard returning mid-confirmation resets the counter.
- **Equal-severity action changes require persistence** (`ACTION_CHANGE_CONFIRM_FRAMES`=2, development/test): covers MOVE_LEFT â†” MOVE_RIGHT direction flips AND forward â†” lateral changes â€” alternating noisy candidates never chatter direction, a persistent genuine change switches after 2 consecutive frames, and re-confirmation of the current action resets the streak (strictly-consecutive semantics).
- **Legacy fallback preserved**: with no usable distance the candidate comes from the spatial Navigator inside DistanceNavigator and is stabilized like any other candidate; risk annotation is optional (action floors alone still stabilize).
- **Data honesty**: decision logic only â€” never fabricates distances, never converts SIMULATEDâ†’MEASURED or STALEâ†’current, never mutates detections; held decisions re-emit the current (action, trigger) signature so existing audio dedup/cooldown behavior is unchanged.
- **Test suite** (`tests/test_temporal_navigator.py`): 38 hardware-free tests â€” stable scenes, immediate escalation, immediate critical STOP, confirmed de-escalation (exact policy verified), risk-spike streak reset, STOP/SLOW_DOWN and CONTINUE/SLOW_DOWN flap suppression, directional jitter suppression + genuine direction change + streak reset, forwardâ†”lateral gating, scene-CRITICAL force-STOP, monotonic escalation ladder, max-risk scene semantics, legacy fallback parity (temporal output equals legacy Navigator actions under unavailable depth), track disappearance (STOP held through a 1-frame detection loss, track id survives), single-frame distance loss, provenance non-promotion, audio-signature stability during holds, reset semantics, no cross-track leakage, config guards, and a full E2E hazard (2.8â†’1.0 m sustained approach: track #1 constant, SIMULATED provenance preserved, monotonic escalation to STOP).

### Changed
- `main.py`: `navigator = TemporalNavigator(DistanceNavigator())` â€” one instance for the application lifetime in both loops (camera and fallback). Legacy Navigator untouched inside the composition.
- `tests/conftest.py`: temporal suite added to the pytest allow-list.

### Verified
- 199/199 hardware-free pytest suite (161 pre-existing + 38 temporal).
- Temporal layer costs ~0.004 ms/frame including the candidate decision (â‰ˆ0.006% of the 15 FPS budget); p95 â‰ˆ 0.005 ms.
- `main.py` smoke test: clean no-device fallback, full annotated chain (tracker â†’ fusion â†’ motion â†’ risk â†’ temporal navigation â†’ audio) runs, audio dedup intact, graceful shutdown.
- DEVELOPMENT/TEST temporal stabilization only: hysteresis values are not calibrated; demonstrates reduced decision jitter and immediate escalation under SIMULATED conditions. Real-world stabilization/safety validation requires MEASURED stereo and Phases 9â€“13.

---

## - 2026-09-13 (Phase 7 â€” Risk Estimation)
### Added
- **RiskEstimator** (`navigation/risk_estimator.py`): per-object risk classification â€” `LOW / MEDIUM / HIGH / CRITICAL` â€” answering "how dangerous is this?" as a layer deliberately separate from MotionEstimator ("what is it doing?"), DistanceNavigator ("what should SINA do?") and AudioManager ("what does the user hear?"). No navigation logic lives in the estimator; no risk logic in tracker/fusion/motion.
- **Transparent rule ladder** (auditable reasons on every assessment): CRITICAL = distance â‰¤ `CRITICAL_DISTANCE_M` or TTC â‰¤ `TTC_CRITICAL_S`; HIGH = TTC â‰¤ `TTC_WARNING_S`, or warning-band distance + (high-priority OR APPROACHING), or high-priority approaching within FAR; MEDIUM = warning-band distance or high-priority within FAR; LOW otherwise. NOT distance-only: motion and priority escalate; a stationary chair and an approaching person at the same distance classify differently.
- **Threshold alignment**: distance bands imported from `config/navigation_distance.py`, high-priority threshold from `config/navigation.py` â€” risk and navigation share one source of truth and cannot silently diverge. Risk-native tunables in `config/risk.py` (TTC bands, TTC minimum rate, anti-flap confirm frames), all labeled DEVELOPMENT/TEST.
- **Trustworthy TTC only**: `TTC â‰ˆ distance / closing_rate` computed only when motion state is hysteresis-confirmed APPROACHING with rate â‰¥ `TTC_MIN_CLOSING_RATE_MPS` (0.1 m/s). STALE/UNAVAILABLE/UNKNOWN/receding/tiny-rate inputs yield `ttc_s=None` â€” never a meaningless TTC. TTC is documented as an ESTIMATE, not a guaranteed collision time.
- **Conservative unknown**: without usable distance (same usability rule as DistanceNavigator â€” shared helper `distance_usable`), high-priority obstacles rate MEDIUM (never silently LOW); low-priority rate LOW.
- **Confidence never lowers risk**: low-confidence detections only add an advisory reason; a shaky person detection at 0.9 m stays CRITICAL.
- **Anti-flap**: escalation is immediate; de-escalation requires `RISK_DROP_CONFIRM_FRAMES` (3) consecutive lower-level proposals (per track; one noisy frame cannot turn CRITICAL into LOW; a single higher proposal resets the pending drop). Untracked objects are assessed statelessly.
- **Provenance honesty**: assessment provenance is MEASURED only from genuinely measured distances (SIMULATED under mock mode); unusable inputs are UNAVAILABLE â€” mirroring the Phase Bâ€“D discipline.
- **Test suite** (`tests/test_risk_estimator.py`): 27 hardware-free tests â€” the full Â§9 scenario matrix (far/near/very-near Ã— stationary/approaching/receding, stale, unavailable, unknown motion, low confidence), TTC gating and boundaries, anti-flap behavior (instant escalation, confirmed de-escalation, monotonic severity under sustained approach), threshold-alignment parity with navigation, and full-pipeline integration (DetectionManager â†’ ObjectTracker â†’ DistanceFusion â†’ MotionEstimator â†’ RiskEstimator) proving navigation decisions byte-identical with and without the risk layer.

### Changed
- `vision/object_detector.py`: `DetectedObject` gained `risk_level`, `risk_reasons`, `risk_ttc_s`, `risk_provenance` (additive, default None â€” backward compatible).
- `main.py`: `risk.update(detections)` called after motion, before navigation, in both loops â€” annotation only this phase (Phase 8 wires risk into temporal navigation). Navigation/audio semantics unchanged.
- `tests/conftest.py`: risk suite added to the pytest allow-list.

### Verified
- 161/161 hardware-free pytest suite (134 pre-existing + 27 risk). RiskEstimator costs ~0.025 ms/frame for 8 objects (0.04% of the 15 FPS budget).
- `main.py` smoke test: clean no-device fallback, risk annotation live in-loop, no behavioral change to navigation or audio.
- SIMULATION-VALIDATED only: risk behavior is demonstrated on simulated distances/motion. Real-world risk calibration depends on MEASURED stereo and calibrated thresholds (Phases 9â€“10); current levels are not safety-calibrated.

---

## - 2026-09-13 (Phase 6 â€” Motion / Approach Estimation)
### Added
- **MotionEstimator** (`vision/motion_estimator.py`): per-track temporal classification of distance behavior â€” `APPROACHING / STATIONARY / RECEDING / UNKNOWN` plus `closing_rate_mps` (positive = distance decreasing = approaching). Dedicated module: no motion logic in tracker, fusion, navigation or audio; no risk logic (Phase 7).
- **Distance history with validity gating** (`config/motion.py`): per-track samples (timestamp, distance, provenance); only MEASURED/SIMULATED distances with positive values enter history â€” `None`/UNAVAILABLE/STALE never become motion evidence, and valid streams are not poisoned by stale frames.
- **Two-half median rate filter**: the estimation window is split into first/second halves; rate = (median distance of first half âˆ’ median of second half) / (median timestamp difference). Medians reject single-frame depth outliers deterministically; half-center pairing has no lag bias for linear motion.
- **Hysteresis bands**: switches INTO APPROACHING/STATIONARY/RECEDING only when the estimated rate is inside that band; dead-zone rates keep the previous state (no classification flicker from noisy rates).
- **Gap safety**: rates use only samples within `WINDOW_SPAN_S` (3 s). After a long detection/staleness gap the estimator honestly reports UNKNOWN until fresh evidence re-accumulates â€” pre-gap rates are never blended across a gap.
- **Provenance honesty for motion**: estimate provenance is MEASURED only when ALL contributing samples are MEASURED; any SIMULATED sample makes the estimate SIMULATED (simulated approach speed can never claim to be a real measurement). Rates are real m/s via injectable clock, not frame-count guesses.
- **Track hygiene**: history purged after `MAX_HISTORY_AGE_FRAMES` (15) consecutive absences; `reset()` clears all state.
- **Test suite** (`tests/test_motion_estimator.py`): 23 hardware-free tests â€” all four states, insufficient history/observation span, noise robustness (no oscillation), hysteresis dead zones, sustained-change reclassification, STALE/UNAVAILABLE rejection, valid-stream integrity, provenance honesty (MEASURED/SIMULATED/mixed), multi-track independence, gap handling, expiry purge, reset, additive-only field guarantee, and full-pipeline integration (DetectionManager â†’ ObjectTracker â†’ DistanceFusion â†’ MotionEstimator â†’ DistanceNavigator) proving navigation semantics unchanged.

### Changed
- `vision/object_detector.py`: `DetectedObject` gained `motion_state`, `closing_rate_mps`, `motion_provenance` (additive, default None â€” fully backward compatible).
- `main.py`: single `MotionEstimator` instance; `motion.update(detections)` called after fusion, before navigation, in both loops. Navigation/audio untouched.
- `tests/conftest.py`: motion suite added to the pytest allow-list.

### Verified
- 134/134 hardware-free pytest suite (111 pre-existing + 23 motion). MotionEstimator costs ~0.046 ms/frame for 8 tracks (0.07% of the 15 FPS budget).
- `main.py` smoke test: clean no-device fallback, motion live in-loop, audio gating unchanged.
- SIMULATION-VALIDATED only: all motion behavior is demonstrated on scripted/simulated distances. Real-world closing-rate accuracy depends on MEASURED stereo (Phase 9â€“10) and is NOT validated.

---

## - 2026-09-11 (Phase 5 â€” Object Tracking)
### Added
- **Deterministic Object Tracker** (`vision/object_tracker.py`): persistent, monotonically increasing `track_id` assignment across frames. Hardware-independent (no DepthAI/YOLO/OpenCV/network), operates purely on `DetectedObject` streams, detection-order independent.
- **Matching algorithm â€” greedy two-pass, one-to-one**: pass 1 matches label-compatible pairs by descending IoU (`MIN_IOU`), pass 2 by ascending centroid distance (`MAX_CENTROID_DISTANCE`); a track matches at most one detection per frame and vice versa. Chosen over ByteTrack/BoT-SORT for determinism, zero dependencies and simple testability at the current prototype stage (motion-model trackers remain a documented escalation path if identity swaps become a measured problem).
- **Track lifecycle**: NEW (birth) â†’ ACTIVE (matched) â†’ MISSING (temporarily undetected, retained up to `MAX_MISSED_FRAMES` â‰ˆ 0.7 s at 15 FPS) â†’ EXPIRED (removed; IDs never reused). `reset()` clears all tracks with IDs staying monotonic.
- **Tracking configuration** (`config/tracking.py`): `MAX_MISSED_FRAMES`, `MIN_IOU`, `MAX_CENTROID_DISTANCE` â€” DEVELOPMENT/TEST tuning, explicitly not real-world-calibrated.
- **Tracking test suite** (`tests/test_object_tracker.py`): 29 hardware-free tests â€” persistence, movement, temporary disappearance, expiration, multi-object same-class, detection-order swaps, label compatibility, one-to-one under duplicates, deterministic crossing behavior, reset, and full data-integrity guarantees (distance / `distance_provenance` / `distance_source` untouched; SIMULATED/STALE never promoted; no distance invented for UNAVAILABLE), plus DetectionManager/ObjectTracker/DistanceFusion/DistanceNavigator integration and an approaching-person E2E (track 1,1,1,1 with navigation escalating CONTINUEâ†’SLOW_DOWNâ†’STOP on unchanged dev thresholds).

### Changed
- `main.py`: single `ObjectTracker` instance integrated in both loops at `DetectionManager â†’ ObjectTracker â†’ DistanceFusion` position; RGB/YOLO/mock-depth/navigation/audio behavior otherwise untouched.
- `tests/conftest.py`: tracking suite added to the pytest allow-list.

### Verified
- 111/111 hardware-free pytest suite (82 pre-existing + 29 tracking); tracker costs ~0.46 ms/frame at 20 tracks Ã— 20 detections (99%+ headroom at the 15 FPS budget).
- `main.py` smoke test: clean no-device fallback, tracker live, audio gating unchanged.
- NOT validated: real-world tracking accuracy (no re-identification; crossing objects may swap identities at the crossing instant â€” geometric limitation, documented in tests).

---

## - 2026-09-11 (Phases Bâ€“D â€” Mock-Depth Development Stack)
### Added
- **DepthProvider Abstraction** (`depth/provider.py`): `DepthProvider` ABC, `DepthMeasurement` value type and the `DistanceProvenance` enum (`MEASURED / SIMULATED / UNAVAILABLE / STALE`) â€” the single boundary all downstream code depends on; DepthAI never leaks past it.
- **Mock Depth Providers** (`depth/mock_provider.py`): `ScenarioDepthProvider` (deterministic (label, region) table) and `BboxSyntheticProvider` (pinhole synthetic) behind a `MockDepthProvider` facade. Every measurement carries provenance `SIMULATED` and a source tag â€” mock values can never masquerade as real sensor readings.
- **Real Stereo Adapter â€” HARDWARE-UNVALIDATED** (`depth/oak_provider.py`): `OakStereoDepthProvider` adapts the gated `CameraManager` stereo stream to the provider interface using the `depth/validity.py` robust statistics. Implemented so the Phase E swap is a config flip; it has NOT been validated on hardware (stereo blocked at USB 2.0, previously unstable pipeline never started in this mode).
- **Provider Factory** (`depth/provider_factory.py`): single mockâ†”stereo swap point driven by `config/mock_depth.USE_MOCK_DEPTH`.
- **Distance Fusion** (`vision/distance_fusion.py`): per-object measurement attachment, provenance stamping, staleness rejection (values older than `MEASUREMENT_STALE_S` are withheld, never silently reused), and UNAVAILABLE passthrough with legacy fallback.
- **Distance-Aware Navigation** (`navigation/distance_navigator.py`): `STOP` â‰¤ 1.2 m / `SLOW_DOWN` or move-away â‰¤ 2.5 m / `CONTINUE` â‰¥ 4 m policy that delegates byte-identically to the legacy `Navigator` whenever no usable distance exists. Thresholds (`config/navigation_distance.py`) are DEVELOPMENT/TEST values, explicitly uncalibrated.
- **Simulated-Value UI Honesty**: overlay renders mock distances as `1.20 m (MOCK)` (`vision/drawing.py`).
- **Stereo Hardware Gate** (`config/camera.py`, `camera/camera_manager.py`): with `ENABLE_STEREO_HARDWARE=False` (current default) the previously unstable stereo pipeline is never built or started; depth stays `DEPTH_DISABLED` and RGB-only operation is the norm. `tests/test_depth_stream.py` sets the flag for its own session as the Phase E hardware test.
- **DepthAI-Free Mock Path**: `config/camera.py` no longer imports DepthAI at module level (stereo enums via lazy accessors); `import depth` pulls no hardware libraries in mock mode.
- **Tests**: `tests/test_mock_depth_stack.py` (35 no-hardware tests: provenance, both mock strategies, staleness, fusion, distance navigation, audio escalation, stereo-swap simulation) and `tests/test_pipeline_mock_e2e.py` (5 end-to-end pipeline tests with a fake detector). `tests/conftest.py` restricts pytest collection to these hardware-free suites (the directory mixes in device-opening probe scripts).

### Changed
- `main.py`: `DistanceNavigator` + fusion wired into both loops (`fusion.update()` â†’ `fuse()` â†’ `decide()` â†’ `audio.update()`); RGB/YOLO/audio paths untouched.
- `vision/object_detector.py`: `DetectedObject` gained `distance_provenance` / `distance_source` (backward-compatible defaults).
- `vision/detection_manager.py`: provenance fields preserved through enrichment.

### Verified
- 81/81 hardware-free pytest suite (mock stack 35, e2e 5, depth validity 19, audio 23); Sprint 4 regression 5/5; live `main.py` boot verified clean no-device fallback (synthetic loop, gated audio).
- Semantic development scenarios: person 1.2 m â†’ STOP, chair 2.5 m â†’ SLOW_DOWN, obstacle 0.7 m â†’ STOP (any region), 4.0 m â†’ CONTINUE, unavailable â†’ legacy fallback, stale â†’ rejected.
- NOT validated: real stereo depth, real-world distance accuracy, stereo robustness, final safety thresholds (software-development scenarios only).

---

## - 2026-09-11 (Phase 2 â€” Stereo Depth Integration)
### Added
- **Aligned Stereo Depth Stream (Phase 2)**: `CameraManager` now builds a stereo branch in the same DepthAI 3.x pipeline as RGB: mono pair (CAM_B/CAM_C) at 640Ã—400@15 GRAY8 â†’ `StereoDepth` (FAST_DENSITY, left-right check, confidence threshold 200 via `initialConfig`) â†’ depth aligned to CAM_A, yielding depth frames pixel-aligned with the 640Ã—400 RGB frame.
- **Depth Sub-Status Health Model**: `DEPTH_DISABLED / DEPTH_WARMING_UP / DEPTH_OK / DEPTH_STALE` with warmup timing, measured FPS, frame counts, and staleness detection (>2s without frames); depth init failures degrade gracefully to RGB-only (logged, never crash).
- **Non-Blocking Depth Acquisition**: `DepthCamera.get_latest_frame()` drains the queue to the newest frame (no stale depth), returns None when empty, normalizes (1,H,W)â†’(H,W); `get_depth_frame()` never raises on device hiccups.
- **Robust Depth Measurement Module** (`depth/validity.py`): invalid-pixel masking (0 + configurable 200mmâ€“20m range), central-ROI edge stripping, median-based region measurement, min-sample/min-valid-ratio rejection (â€œunknown is not safeâ€), frame-level validation reports.
- **Depth Validity Unit Tests** (`tests/test_depth_validity.py`): 19 no-hardware tests covering masking, ROI, robustness to outliers, rejection thresholds.
- **Phase 2 Hardware Test** (`tests/test_depth_stream.py`): production-path RGB+depth streaming test measuring warmup, FPS, validity, center-distance stability; exit codes 0=PASS / 1=FAIL / 2=NO DEVICE; `--preview` flag for visual check.

### Changed
- `config/camera.py`: mono reconfigured 1280Ã—720@30 â†’ 640Ã—400@15 (RGB-aligned depth, unified 15 FPS, ~4Ã— less USB bandwidth after prior X_LINK instability at high profiles; 720p documented as fallback); added stereo confidence threshold, depth validity range, ROI/valid-ratio thresholds, warmup constants.

### Verified
- 19/19 depth validity tests; 23/23 audio tests (regression); 5/5 Sprint 4 scenarios (regression); `main.py` boots and degrades gracefully with no device present.
- Hardware depth validation pending OAK-D reconnection (`tests/test_depth_stream.py` exits NO DEVICE until then).

---

## - 2026-09-11
### Added
- **Phase 1 â€” Audio Guidance (restored & verified)**: Rebuilt the missing Sprint 5 audio subsystem as `audio/` (`Speaker`, `Announcer`, `MessageBuilder`, `AudioManager`) after confirming it was never committed to the repository.
- **Asynchronous TTS Worker**: `audio/speaker.py` owns the pyttsx3 (SAPI5) engine on a dedicated daemon thread with a bounded queue; `speak()` never blocks the camera loop and speech failures cannot crash the vision pipeline.
- **Announcement Gating Policy**: `audio/announcer.py` implements state-signature deduplication (`ACTION|label|region|distance-bucket`), per-action cooldowns (STOP 1s, lateral 3s, CONTINUE 5s), priority-based safety escalation, and 0.5 m distance-closing escalation.
- **Anti-Jitter Distance Handling**: 0.5 m distance rounding plus near/mid/far bucketing so depth noise never produces speech chatter; singular/plural meter grammar handled.
- **Context-Aware Messages**: `NavigationDecision.trigger` (additive field) identifies the obstacle that caused a decision, enabling "Person at 1.5 meters ahead. Please stop." vs "Obstacle on your right. Move left." wording.
- **Audio Unit Tests**: `tests/test_audio_logic.py` â€” 23 deterministic tests with an injectable clock (no sleeping, no engine) covering dedup, cooldowns, escalation, suppression, and queue contracts.
- **Live TTS Smoke Test**: `tests/smoke_tts.py` verifies non-blocking updates (<1 ms), audible playback, exact gating over a clock-driven stream, and clean shutdown on real hardware.
- **Test Packaging**: `tests/__init__.py` added so logic tests import shared fixtures and are discoverable by pytest.

### Changed
- `main.py`: minimal integration â€” `AudioManager` created once, `audio.update(decision)` called per frame, `audio.shutdown()` in both `finally` paths. Camera/vision/navigation code untouched.
- `requirements.txt`: populated with actual runtime dependencies (pyttsx3 added).

### Fixed
- pyttsx3 `runAndWait()` driving pattern corrected after live testing exposed `"run loop not started"` engine errors; speech now plays reliably on SAPI5.

---

## - 2026-07-10
### Added
- **Asynchronous Audio Infrastructure**: Implemented a multi-threaded `Speaker` class utilizing a background `ThreadPoolExecutor` to offload heavy Text-to-Speech (`pyttsx3`) calls, maintaining a steady 30 FPS camera loop.
- **Context-Aware Event Signatures**: Introduced the `NavigationState` token structure tracking combinations of actions, labels, regions, and distance buckets to instantly detect spatial scene shifts.
- **Priority-Based Overrides**: Created a strict threat-level hierarchy (`PRIORITY_MAP`) allowing safety-critical alerts (e.g., `STOP`) to instantly bypass or interrupt active voice cooldowns.
- **Telemetry Anti-Jitter**: Added 0.5-meter distance rounding and range bucketing (`near`, `mid`, `far`) to silence repetitive speech stutter caused by minor visual sensor noise.
- **Unified Audio Orchestration**: Built the `AudioManager` to coordinate phrase lookups and state management through a single interface, isolating `main.py` from underlying speech engine logic.
- **Automated Verification Testing**: Deployed automated validation scripts (`test_audio.py`, `test_state_audio.py`, and `test_production_audio.py`) to systematically verify time-gating, state switches, and priority overrides.

### Changed
- Refactored `main.py` to cleanly initialize, handle, and close down the `AudioManager` resources within both the live camera feed pipeline and the synthetic fallback loop.
