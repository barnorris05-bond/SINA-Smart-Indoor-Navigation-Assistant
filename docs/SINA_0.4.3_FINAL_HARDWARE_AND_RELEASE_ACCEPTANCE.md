# SINA 0.4.3 — Final Hardware, Overlay, Security and Distribution Acceptance

**Verdict:** `READY FOR FINAL REVIEW WITH LIMITATIONS`. Suitable for internal use
and controlled external testing. **Not** suitable for public distribution: both
binaries are unsigned and no OAK-D stereo hardware was available.

**Scope of this document:** everything below was executed on 2026-12-02 against
the `0.4.3-final-candidate-2026-12-02` build on the machine described in §1.
Nothing here was inferred from source inspection alone unless it says so.
Nothing was committed, pushed, tagged, uploaded or deployed.

> **Revision 2 addendum (later the same day).** The OAK-D arrived after §1–§13
> were written, so §3, §4, §5, §12 and §13 are superseded by §14 below. The
> short version: the OAK-D is **present** and boots, but links at **USB 2.0**,
> so stereo depth is still unvalidated; the native window was **visually
> reviewed**; three further defects were found and fixed (OAK USB gate, camera
> lost-device handling, misleading depth banner); and both binaries were rebuilt
> as `0.4.3-final-candidate-2026-12-02-r2` with new hashes.

> **Revision 3 addendum (fresh hardware and dependency pass).** On this current
> machine state, the OAK-D-S2 remains present and the project diagnostic confirms
> `UsbSpeed.HIGH` (USB 2.0). Stereo depth was not initialized and no depth frames,
> calibration, or measurement were claimed. The exact r2 installer and portable
> hashes supplied for this task matched the actual files. Fresh pytest, unittest,
> USB/webcam/CLI/detector, security, geometry, simulator, API, build and compile
> checks passed. Webcam disconnect/reconnect, expanded/wake overlay visuals,
> interactive NSIS wizard, additional DPI levels, and multi-monitor testing remain
> externally blocked or not performed; no ONNX weights or trusted code-signing
> prerequisites are present.

---

## 14. Revision 2 — OAK-D on hardware, visual review, lifecycle fixes

### 14.1 OAK-D is present, and blocked by the link, not by absence

`depthai==3.7.1` (the project's documented OAK runtime, `requirements-oak.txt`)
was installed into the test venv only; nothing was flashed and no firmware
update was performed. The project's own diagnostic
(`tests/hardware/probe_oak_stereo_diagnostic.py`) reports:

```
[device] id       : 184430102190ED0F00
[device] platform : RVC2
[device] product  : OAK-D-S2
[device] usbSpeed : UsbSpeed.HIGH
[device] CameraBoardSocket.CAM_A: IMX214 4208x3120
[device] CameraBoardSocket.CAM_B: OV7251 640x480
[device] CameraBoardSocket.CAM_C: OV7251 640x480
[device] stereoPairs: NONE
[usb] gate: reported speed = UsbSpeed.HIGH
[FAIL] USB GATE: USB 3.x-class operation not confirmed.
       HARDWARE BLOCKED — NO VALIDATION PERFORMED.
```

Boot itself works (3.02 s to `BOOT_OK`). The device enumerates from
`X_LINK_UNBOOTED` and is identified as an OAK-D-S2. **No depth frame,
calibration, stereo pair validation or measurement exists**, and none is
claimed. To resolve: connect the same device through a USB 3 port with a USB 3
data cable, directly on the host (no hub), and re-run the diagnostic — no code
change is required.

### 14.2 Defect: the stereo path looped forever instead of failing

With the device on a USB 2.0 link, `main.py --provider oak` built the stereo
branch anyway. DepthAI then dropped the XLink connection and reconnected in a
loop (`Couldn't read data from stream: '__x_3_depth' X_LINK_ERROR`, repeated
device crash dumps) and the run had to be killed after 90 s (exit 124). That
contradicts the documented policy that USB 2.0 is a hard failure, and it never
surfaced an honest state to the user.

**Fix:** `camera/usb_link.py` (DepthAI-free) plus a fail-closed pre-flight in
`CameraManager._initialize_depth_stream`. If the negotiated speed is not
`SUPER`/`SUPER_PLUS` — **or cannot be confirmed at all** — the stereo branch is
not built, `depth_status` stays `DEPTH_DISABLED`, and the reason is logged:

```
STEREO depth DISABLED: OAK-D negotiated HIGH (USB 2.0-class). USB 3.x is
required for the stereo pipeline; ... Depth will report UNAVAILABLE.
```

Same command after the fix: **exit 0 in under a second**, with
`depth=oak_stereo (stereo DEPTH UNAVAILABLE: DEPTH_DISABLED - no depth
measurement)` and `distance provenance: UNAVAILABLE=1`. RGB frames still flow
(29 fps measured on the USB 2.0 link), so the HUD keeps working without
pretending to measure distance. Covered by `tests/test_usb_link.py` (3 tests).

### 14.3 Defect: a lost camera kept serving its last frame forever

`WebcamFrameSource.read()` returned the newest captured image regardless of its
age, so an unplugged or stalled camera would keep feeding the pipeline the same
pixels. The renderer's staleness detection keys on *arriving frames*, so the HUD
would have kept presenting old perception as live.

**Fix:** once the newest capture is older than `STALL_AFTER_S = 2.0` (the same
window `is_stale` already used), `read()` returns `None`, which the runner
already treats as end-of-stream. The capture thread's reconnect loop still
recovers a short interruption, so a brief hiccup is not fatal. Covered by two
tests: permanent loss stops the stream, and a brief interruption recovers with
**exactly one** capture thread (no duplicate threads).

### 14.4 Defect: the startup banner overstated depth provenance

`app/cli.py` printed `(MEASURED stereo)` for anything that was not `mock` —
including `--provider monocular`, which is an *estimate*, and an OAK run whose
depth was disabled. That is a provenance overstatement in the one line a user
reads first.

**Fix:** `_depth_note()` now distinguishes SIMULATED (mock), ESTIMATED
(monocular), `stereo DEPTH UNAVAILABLE: <status>` (OAK without flowing depth),
and MEASURED stereo only when `camera.is_depth_available()` is true. Covered by
four tests in `tests/test_cli.py`.

### 14.5 Native overlay — visual review (not just window styles)

The packaged portable was launched, allowed to settle, and a tight region around
the HUD was captured from the live screen and inspected. Observed: a rounded
dark liquid-glass pill reading `SINA` with a `Waiting` chip and a speaker icon,
floating over the underlying application window, whose text remains visible
right up to the pill's rounded edge. **No opaque or white rectangle, no visible
clipping, no stray border.** The pill sat at 365,145 → 665,210 (300×65 px at
125%) and closed cleanly on `WM_CLOSE`.

Limits of this review: only the collapsed idle pill was seen, over one
application window, with no engine attached (hence `Waiting`). Expanded panels,
context-selection/wake overlays over other application classes, hover states and
click-through hit-testing were **not** visually reviewed.

### 14.6 DPI and multi-monitor

- **DPI: 125% only.** Correct scaling was confirmed physically (240×52 DIP →
  300×65 px). 100/150/175/200% are **not tested**; changing Windows scaling
  would alter the user's live desktop, and `--force-device-scale-factor` only
  changes renderer scale, not the native DPI contract, so it was not used as a
  substitute claim.
- **Multi-monitor: not tested.** Exactly one display (`\\.\DISPLAY1`,
  1920×1200) is attached.
- The interactive NSIS wizard was **not** exercised; installation was silent.

### 14.7 Revision 2 artifacts and regression

| Artifact | Bytes | SHA-256 | Signing |
|---|---:|---|---|
| `SINA Setup 0.4.3.exe` | 186,744,498 | `5CA20FEE303AF46750EECFD0D9874C04607526B1FB37D85F6805812727CF5C13` | NotSigned |
| `SINA 0.4.3.exe` | 168,443,160 | `29F120A48D5A2D9DC7541CBCE5E417B87199C1DDAF2FDA3AAF72EEA1B8143E28` | NotSigned |

Build ID `0.4.3-final-candidate-2026-12-02-r2`; the previous final candidate
(`B942B937…`, `F9E2C2F9…`) and the remediation candidate are archived beside it
and were not overwritten.

Fresh results on this build: npm audit **0**, production audit **0**,
TypeScript **pass**, security **5/5**, geometry **9/9**, simulator **3/3**,
backend API **3/3**, pytest **785 passed + 16 subtests**, unittest **383
passed**, compileall **pass**, packaged smoke on the original portable,
relocated portable (spaces) and installed copy **all PASS**, silent uninstall
removed files and shortcuts while preserving user data, zero orphan processes.

Signing is unchanged: no certificate in either store, no `signtool.exe`, no
Windows SDK `bin` directory — binaries remain unsigned and verification remains
impossible until a trusted certificate exists.

---

## 1. Candidate identity and repository state

| Field | Value |
|---|---|
| Worktree | `C:\Users\Norris\copilot-worktrees\SINA-Smart-Indoor-Navigation-Assistant\barnorris05-bond-reimagined-sniffle` |
| Branch | `barnorris05-bond-web-simulator-acceptance` |
| HEAD | `9a8bdccab890541049366c0d4c3e5dc20676a939` |
| Source state | Modified, uncommitted worktree (the base commit alone does not reproduce this build) |
| Candidate build ID | `0.4.3-final-candidate-2026-12-02` |
| Build command | `cd frontend; npm run dist` → electron-builder 26.18.0 |
| Packaged Electron / Chromium / Node | 45.6.0 / 156.0.8078.114 / 24.23.0 |
| Bundled Python | 3.13.9 (NumPy 2.5.5, OpenCV 5.1.0) |
| Test interpreter (suite) | CPython 3.13.15 venv, project requirements |
| OS | Windows 11 Home Single Language 26H2, build 10.0.26300 |
| Display | 1 × 1920×1200 (Intel Graphics), Windows scaling 125% |

Two earlier `0.4.3-remediation-candidate-2026-12-02` binaries were preserved
byte-for-byte before this rebuild in
`frontend/release/0.4.3-remediation-candidate-2026-12-02/` (installer
`FF4C390F…B4BD53`, portable `63AB1390…A69C5D`). They are unchanged and are not
reused for the measurements below.

---

## 2. Defects found and fixed in this phase

### 2.1 Webcam frames were stamped with read time, not capture time

`camera/webcam.py` keeps a single "latest frame" slot served by a background
capture thread. `read()` previously set `Frame.timestamp = time.time() - start`
at the moment of the **call**. A stalled or slow camera keeps returning its last
image, so every read produced a *newer* timestamp for an *unchanged* frame:

- `SinaPipeline.process()` calls `self.clock.set(frame.timestamp)`, so a frozen
  feed advanced the pipeline clock (and therefore motion/fusion staleness
  reasoning) with no new pixels;
- the recorder and every `FrameResult` recorded a time the frame was never
  captured at.

**Fix:** the capture thread stores `_latest_capture_elapsed` when a frame is
actually read from the device, and `read()` reports that value. The frame's
`index` and image are unchanged; only truthfulness of the timestamp changed.

**Evidence the fix works on real hardware:** 60 reads of the live camera
produced only **39 distinct capture timestamps** — duplicate reads of the same
capture now share one timestamp instead of inventing 60. Regression tests
`test_webcam_frame_timestamp_is_capture_time_not_read_time` and
`test_webcam_timestamps_advance_for_new_captures` cover both directions.

### 2.2 IPC sender rejection had no injected negative test

The guard comparing `event.sender`, `senderFrame`, `mainFrame`, window liveness
and the trusted URL lived inline inside `main.ts`, so the "malicious sender is
rejected" claim could not be tested without a compromised renderer.

**Fix:** the guard is now the pure function `isTrustedIpcSender()` in
`frontend/electron/securityPolicy.ts`, called by `assertTrustedIpcSender()` in
`main.ts` (unchanged behaviour: throws and performs no privileged work). It
takes structural types, so real Electron objects satisfy it while tests can
inject forged senders. Five security tests now run, including a dedicated
negative group covering: a foreign `WebContents` that forged the trusted URL, a
subframe inside the correct `WebContents`, a window that already navigated away,
a destroyed window, a missing trusted baseline, and a null/absent sender frame
(rejected without throwing).

---

## 3. Physical camera (webcam)

| Item | Result |
|---|---|
| Devices present | **ASUS FHD webcam** (`USB\VID_3277&PID_0018&MI_00`) and **ASUS IR camera** (`…&MI_02`), both `OK` in Device Manager |
| Provider path | `camera/webcam.py` → `WebcamFrameSource` (OpenCV DSHOW), driven by `main.py --webcam` |
| Working index | `0` |
| Initialization | Passed |
| Frame acquisition | 60 frames in 1.5 s, non-blank, `uint8` BGR |
| Resolution | 640×480 (requested 640×480) |
| Measured rate | 31.31 fps (requested 30) |
| Timestamps | Monotonic; shared by duplicate reads of one capture (see §2.1) |
| Staleness flag | `is_stale == False` while live |
| Clean release | `close()` in 359 ms, device handle released, capture thread gone, `read()` after close returns `None` |
| Index 1 / 2 | Unavailable — OpenCV DSHOW reports no second UVC capture index; the IR camera is not exposed as a colour stream |
| Full engine run | `main.py --webcam 0 --provider mock --max-frames 30 --headless --no-audio` exited **0**; HUD/telemetry emitted `SLOW_DOWN` with the honest warning *"live source with the mock provider: distances are SIMULATED placeholders, not measurements"* |

**Lifecycle / privacy:** the camera is opened only on an explicit
`--webcam`/engine configuration, never silently at HUD startup. No frame was
written to disk or transmitted; the probe and engine run kept everything in
process memory. Disconnect/reconnect while capturing was **not** exercised (see
§11) — the reconnect loop exists in `_capture_worker` but was not driven by
unplugging hardware.

**Detection:** live frames were processed with the motion detector. No ONNX
weights are bundled and `ultralytics` is not installed, so model-backed
detection remains unverified.

---

## 4. OAK-D and depth — BLOCKED

- No Luxonis/OAK USB device is present: the PnP enumeration for vendor ID
  `03E7` returns nothing. USB 3.x controllers exist, but there is no device.
- `depthai` is not installed in the test environment.
- No depth frame, calibration, or stereo measurement was produced.

`OAK-D`/stereo depth therefore remains **unvalidated on hardware**. The mock and
monocular providers were exercised only through the existing offline suite.
No depth accuracy, calibration state, or depth-unit correctness is claimed.

---

## 5. Native Windows overlay

Probed with a per-monitor-DPI-aware Win32 helper against the running packaged
portable executable (launched by the probe, closed with `WM_CLOSE`, no
synthetic input).

| Property | Observed |
|---|---|
| Window style | `0x14020000` — no `WS_CAPTION`, no `WS_THICKFRAME` (frameless) |
| Extended style | `0x00280028` — `WS_EX_LAYERED`, `WS_EX_TRANSPARENT`, `WS_EX_TOPMOST` |
| Transparency | Layered window; renderer `html`/`body` backgrounds are `rgba(0, 0, 0, 0)` |
| HUD surface | `.notch-capsule` painted `rgba(23, 23, 25, 0.78)` with `backdrop-filter: blur(24px) saturate(1.9)` (liquid glass intact) |
| White-page check | Passed — no opaque root background; no opaque window backdrop |
| Startup sequence | A full-screen (1920×1200), click-through `LiquidWakeOverlay` runs ~1.4 s, then the window settles to the collapsed pill |
| Settled window | **300 × 65 physical px = 240 × 52 DIP at 125%** — exactly the size the renderer requests |
| Focus | `GetForegroundWindow() != HUD hwnd` — it never steals focus (`showInactive()`) |
| On-screen | Window fully inside an attached display |
| Horizontal overflow | None (`scrollWidth == innerWidth` in the packaged renderer) |
| Close | Graceful exit; 0 leftover `SINA` and 0 leftover `python` processes |

Real-application layering (browser, Explorer, editor, terminal, full-screen
apps) was **not** visually reviewed; see §11.

---

## 6. Multi-monitor and DPI

- **Multi-monitor: BLOCKED** — exactly one display (`\\.\DISPLAY1`,
  1920×1200) is attached. Moving the HUD between displays, changing the primary
  display, and display disconnect/reconnect could not be exercised.
- **DPI: 125% verified only.** Integer DIP→physical scaling is correct
  (240×52 DIP → 300×65 px). 100%, 150%, 175% and 200% were not tested, because
  changing the system scaling would alter the user's live desktop.
- Off-screen recovery is covered by the existing geometry tests (9/9) and the
  `display-*` listeners that re-clamp the window, but not by a live topology
  change.

---

## 7. Electron security

| Check | Result |
|---|---|
| Context isolation / sandbox / node integration | `true` / `true` / `false`; renderer `window.require` and `window.process` are `undefined` |
| Preload surface | 14 named methods; no generic `ipc`/`send`/`invoke`/`require` | 
| IPC positive path | All 13 channels used by the HUD work (resize, click-through, engine, config, overlay modes) |
| IPC negative path | 5/5 tests; forged sender, subframe, navigated frame, destroyed window, missing baseline, malformed frame all rejected without throwing |
| CSP present in package | Yes — `script-src 'self'`, `object-src 'none'`, no `'unsafe-eval'` |
| CSP enforced | Injected inline `<script>` blocked; remote `https://example.invalid` script blocked |
| Navigation | `location.href = 'https://example.invalid/pwn'` left the page on its `file://` entry point |
| `window.open` | Denied (returns `null`); external links restricted to the official releases URL |
| Permissions | `setPermissionRequestHandler` and `setPermissionCheckHandler` deny everything |
| Fuses | `runAsNode`, `NODE_OPTIONS`, `--inspect` off; ASAR integrity + only-load-from-ASAR on |
| Developer paths / secrets | None in the ASAR; no signing material, no test files, no source maps |

**Limitation:** transport-level injection of a malicious IPC sender into the
packaged main process is not possible from outside (that is the point of the
design), so the rejection was proven by injecting fakes into the exact
production guard plus the packaged navigation/CSP/popup negatives above — not by
a hostile second window inside the shipped binary.

**CSP caveat recorded for future test authors:** `eval()` cannot be used to
prove CSP from CDP, because DevTools evaluation is exempt from the page policy.

---

## 8. Installer and portable acceptance

All runs used isolated `LOCALAPPDATA` directories and explicit ports; runs were
serial.

| Test | Result |
|---|---|
| Portable, original path (`frontend/release/0.4.3/`) | PASS |
| Portable, relocated copy under `…\Temp\SINA Relocated Test\` (spaces) | PASS |
| Installer silent install to `…\Temp\SINA Install Test\` (spaces) | Exit 0 |
| Start-menu and desktop shortcuts created | Yes (`SINA.lnk` both) |
| Installed `SINA.exe` packaged smoke | PASS |
| Silent uninstall | Exit 0; install directory and both shortcuts removed |
| User data after uninstall | Preserved (`sina-config.json`, `logs/` intact) |
| Orphan processes after close/uninstall | 0 `SINA`, 0 `python` |

Every packaged smoke run verified: renderer title, preload bridge present,
`require`/`process` absent, CSP enforced, untrusted navigation blocked,
`window.open` denied, unsafe URL rejected, resize and click-through IPC,
engine health, authenticated telemetry, engine restart, engine stop, app exit,
and persisted configuration/logs.

**Not performed:** the interactive NSIS wizard was not clicked through (silent
install only), so the wizard's pages are visually unverified.

---

## 9. Browser simulator and responsive matrix

Built `frontend/dist` served on `127.0.0.1:4180` (no engine running).

| Width | Horizontal overflow | HUD present | Notes |
|---:|---|---|---|
| 360 | none (−15) | yes | shell 325 px |
| 390 | none (−15) | yes | shell 355 px |
| 796 | none (−15) | yes | `SIMULATED` provenance visible |
| 1280 | none (−15) | yes | shell 440 px |
| 1920 | none (−15) | yes | shell 440 px |

Console contained no JavaScript exceptions. Network errors were only:
repeated `GET http://127.0.0.1:8765/telemetry → ERR_CONNECTION_REFUSED` (no
local engine, expected), one `ERR_BLOCKED_BY_CSP` from this reviewer's own
iframe probe, and a `navigator.vibrate` gesture warning. No third-party
endpoints were contacted.

Browsing the simulator did not change any public website content.

---

## 10. Full test matrix (executed this run)

| Test | Result | Notes |
|---|---|---|
| `npm audit` | 0 vulnerabilities | 395 dependencies |
| `npm audit --omit=dev` | 0 vulnerabilities | |
| `npm run typecheck` | Pass | `tsc --noEmit`, exit 0 |
| `npm run build` (renderer + electron) | Pass | Vite 6.4.6; main 35.9 kB, preload 2.5 kB |
| `npm run test:security` | 5/5 | 3 pre-existing + 2 new IPC-negative |
| `npm run test:geometry` | 9/9 | |
| `npm run test:simulator` | 3/3 | |
| `npm run test:backend-api` | 3/3 | |
| `pytest -q` | **776 passed, 16 subtests** | +2 new webcam tests over the 774 baseline |
| `unittest discover` | **379 passed** | |
| `compileall` | Pass | exit 0 |
| Packaged smoke (portable, original) | Pass | |
| Packaged smoke (portable, relocated) | Pass | |
| Packaged smoke (installed) | Pass | |
| Native window probe | Pass | §5 |
| Webcam hardware probe | Pass | §3 |
| Engine with live webcam | Pass | 30 frames, exit 0 |
| OAK-D | **Blocked** | No device |

Security tests went from 3 to 5 assertions in the suite; the packaged smoke
gained CSP-enforcement, navigation-block, popup-deny, bridge-surface and
transparency checks.

---

## 11. Not tested / blocked (explicit)

1. **OAK-D / stereo depth on hardware** — no device attached.
2. **Multi-monitor behaviour** — single display only.
3. **DPI at anything other than 125%** — system scaling left untouched.
4. **Visual review of the HUD over real applications** — no screenshots were
   taken and no window was driven; the overlay was accepted structurally, not
   by eye.
5. **Camera unplug/replug during capture** — reconnect code exists, not driven.
6. **Interactive installer wizard** — silent install only.
7. **ONNX/YOLO model detection** — weights not bundled.
8. **SmartScreen/antivirus reputation** — untestable without a signature.

---

## 12. Authenticode signing — BLOCKED, not attempted

Discovery (non-destructive):

- `Cert:\CurrentUser\My` — empty.
- `Cert:\LocalMachine\My` — empty.
- `signtool.exe` — not on `PATH`; no Windows SDK `signtool.exe` found under
  `C:\Program Files (x86)\Windows Kits\10\bin`.

No certificate, no private key, no signing tool. Nothing was generated,
imported, exported or purchased, and the binaries remain unsigned. electron-
builder confirmed the same during the build (`no code signing certificate
configured, signing is skipped`).

To sign later, all of the following are required:

1. An OV or EV Authenticode code-signing certificate from a publicly trusted CA
   (EV is recommended for SmartScreen reputation; neither guarantees it).
2. The certificate with its private key in a protected store or a hardware
   token/HSM, usable by the build or a signing service.
3. Windows SDK `signtool.exe` (or an approved signing service integration).
4. An RFC 3161 timestamp URL.
5. SHA-256 digest: `signtool sign /fd SHA256 /tr <tsa> /td SHA256 /a <file>`,
   then `signtool verify /pa /all /v /tw <file>`.
6. Recompute sizes and SHA-256 after signing — the hashes in §13 will no longer
   apply, and must never be reused.

A valid signature would not by itself establish SmartScreen reputation or
antivirus clearance.

---

## 13. Final artifact inventory

| Artifact | Path | Bytes | SHA-256 | Signing |
|---|---|---:|---|---|
| NSIS installer | `frontend\release\0.4.3\SINA Setup 0.4.3.exe` | 186,739,960 | `B942B9377551FA9A2A714E305954E6542429406B2A85BFCC21719A932F2D74D6` | NotSigned |
| Portable | `frontend\release\0.4.3\SINA 0.4.3.exe` | 168,424,562 | `F9E2C2F904A98FD6DC5A16D237E84246AECDBBE9BE5DE28183C15C6F2DE05D99` | NotSigned |

Preserved superseded candidate (unchanged, archived before the rebuild):

| Artifact | Path | Bytes | SHA-256 |
|---|---|---:|---|
| Installer | `frontend\release\0.4.3-remediation-candidate-2026-12-02\SINA Setup 0.4.3.exe` | 186,739,615 | `FF4C390F0D28F6E06E69534105579EAFBFFBBC9E4049BDD1A189663148B4BD53` |
| Portable | `frontend\release\0.4.3-remediation-candidate-2026-12-02\SINA 0.4.3.exe` | 168,430,381 | `63AB13906829FC255EEFD5005437E5A8D2B6F69FCAA8019217A75DB008A69C5D` |

Historical 0.4.2 binaries were not touched.

---

## 14. Release decision

- **Internal testing:** suitable.
- **Controlled external testing:** suitable, provided testers are told the build
  is unsigned, the bundled data is simulated, and OAK-D is unvalidated.
- **Public distribution:** **not suitable** until (a) both binaries carry a
  trusted Authenticode signature with a timestamp and (b) OAK-D/stereo depth is
  accepted on real hardware, or the product is explicitly published without a
  depth-hardware claim.

**Single next action:** obtain a trusted code-signing certificate and re-sign
the installer and portable from this source state, then verify with
`signtool verify /pa`, and record the new hashes.
