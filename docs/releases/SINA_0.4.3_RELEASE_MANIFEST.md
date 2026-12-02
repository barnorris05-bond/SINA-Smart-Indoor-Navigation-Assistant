# SINA 0.4.3 Windows Engineering Candidate Manifest

**Status:** `READY FOR FINAL REVIEW WITH LIMITATIONS`. Dependency findings are
resolved, both Windows targets passed local acceptance, the physical webcam and
the native overlay were accepted on one machine, and IPC sender rejection is
now covered by injected negative tests. Not approved for public distribution:
the binaries are unsigned, and the attached OAK-D-S2 links at USB 2.0 so
stereo depth could not be validated. Not published, uploaded, signed, or
deployed. Full evidence:
[SINA 0.4.3 final hardware and release acceptance](../SINA_0.4.3_FINAL_HARDWARE_AND_RELEASE_ACCEPTANCE.md).

**Revision 3 verification (2026-12-02):** The supplied r2 hashes and sizes
matched the two existing files exactly. Fresh pytest reported 785 passed plus
16 subtests; unittest discovery reported 383 passed; targeted USB/webcam/CLI/
detector tests passed 49/49; Electron security 5/5, geometry 9/9, simulator
3/3 and backend API 3/3 passed. The OAK-D-S2 reported `UsbSpeed.HIGH`, so r3
adds no stereo-depth evidence. No artifact was rebuilt because no shipped code
changed, and no binaries were signed or replaced.

## Build identity

| Field | Verified value |
|---|---|
| Product version | 0.4.3 |
| Candidate build ID | `0.4.3-final-candidate-2026-12-02-r2` (supersedes the preserved `0.4.3-final-candidate-2026-12-02` and `0.4.3-remediation-candidate-2026-12-02`) |
| Platform / package architecture | Windows x64 |
| Build command | `cd frontend; npm run dist` |
| Build output | `frontend\release\0.4.3\` (gitignored) |
| Builder | electron-builder 26.18.0 |
| Packaged Electron | 45.6.0 |
| Packaged Chromium | 156.0.8078.114 |
| Packaged Node.js | 24.23.0 |
| Bundled Python | 3.13.9 |
| Source branch | `barnorris05-bond-web-simulator-acceptance` |
| Build-base HEAD | `9a8bdccab890541049366c0d4c3e5dc20676a939` |
| Source state | Modified, uncommitted worktree; the base commit alone does not reproduce this build |
| Artifact timestamps | Installer: 2026-12-02 13:44; portable: 2026-12-02 13:50 (local; rebuilt after the OAK USB-gate and camera-loss fixes) |

Version 0.4.2 was never publicly released. Version 0.4.3 was used for this
separate candidate so the existing 0.4.2 executables and their manifest remain
unchanged. The full artifact paths are under:

`C:\Users\Norris\copilot-worktrees\SINA-Smart-Indoor-Navigation-Assistant\barnorris05-bond-reimagined-sniffle\frontend\release\0.4.3\`

## Electron release selection

Electron **45.6.0** is the latest official stable release and is now available
from npm. The release page reports Chromium 156.0.8078.114 and Node.js
24.23.0. The dependency is pinned exactly to 45.6.0, and the project Node.js
minimum is 22.12.0 to match Electron's npm package requirement. The rebuilt
package user agent confirmed Electron 45.6.0 and Chromium 156.0.8078.114;
acceptance limitations are recorded below.

## Dependency audit and remediation

The pre-remediation audit reported **1 high and 6 moderate findings**. The
final `npm audit` and `npm audit --omit=dev` both report **0 vulnerabilities**.
The lockfile is synchronized to the current 0.4.3 package manifest and
clean-installed successfully.

| Baseline finding | Exact dependency path | Advisory scope | Final remediation |
|---|---|---|---|
| High `tar@7.5.24` | `electron-builder@26.18.0` → `app-builder-lib@26.18.0` → `tar@^7.5.7`; and `app-builder-lib` → `@electron/rebuild@4.2.1` → `node-gyp@12.4.0` → `tar@^7.5.4` | Seventeen npm advisories: GHSA-25mm-r35j-6hgm, GHSA-mhqm-9wj8-w7r4, GHSA-jmj2-9c5q-vw73, GHSA-hqgx-p3r3-2cfg, GHSA-gvrf-jx37-rjv5, GHSA-6wwr-g865-f46r, GHSA-4pf9-5fpx-xmr6, GHSA-3wwj-8j6r-q339, GHSA-98v3-7xjr-fg83, GHSA-wpwg-r92p-fjjh, GHSA-rgjp-p5j7-w36x, GHSA-qv2w-fc3h-pm27, GHSA-p96f-8xj2-g85p, GHSA-mpg7-vg3p-wc3m, GHSA-ffhw-4r4q-5cwv, GHSA-7c32-79xj-j3jp, GHSA-72fp-85cc-g945. Every affected range includes 7.5.24: ranges below 8.0.0 (some with lower bounds >=7.0.0, >=7.5.0, >=7.5.5, or >=7.5.22), except GHSA-7c32-79xj-j3jp, below 8.0.2. First patched versions are 8.0.0 or 8.0.2. These affect archive parsing, symlink containment, extraction completion, or resource use. | Root override to `tar@8.0.5`, beyond every advisory's first fixed version; CJS create/extract calls exercised and both Windows packaging targets completed. Both consumers resolve 8.0.5. |
| Six moderate build-chain findings; `minimatch@10.2.6` and `9.0.9` | `app-builder-lib@26.18.0` and `@electron/universal@2.0.3` under electron-builder; npm aggregates the affected parents `app-builder-lib`, `dmg-builder`, `electron-builder-squirrel-windows`, `@electron/universal`, and `electron-builder` | GHSA-g3hv-75wg-m249: `>=7.0.0, <11.0.1` (patched 11.0.1), globparts amplification; GHSA-c859-jr93-m5j4: `>=7.4.0, <=11.0.7` (patched 11.0.8), escape output mismatch. | Range-scoped overrides map `minimatch@^10.2.5` and `minimatch@^9.0.3` to `11.0.10`. The `Minimatch` CJS API passed; unaffected 3.x/5.x consumers remain on compatible versions. |

No compatible parent release was available in the configured registry:
electron-builder/app-builder-lib 26.18.0 still declares tar 7.x and
minimatch 10.x; `@electron/universal` 2.0.3 declares minimatch 9.x. npm's
suggested electron-builder 25.1.0 change is a major downgrade and was not
applied. The overrides are justified by the advisories' patched ranges,
Node >=22 compatibility, direct API checks, a valid clean-installed dependency
tree, zero final audit findings, and successful Windows packaging. The build's
Electron download used ZIP, and the selected Windows NSIS/portable targets
have no native Node add-ons, so the tar extraction route was not exercised in
this build; the vulnerable build-time package is nevertheless patched. None
of these packages are included in the nine-entry application ASAR.

## Verified artifacts

| Distribution | Exact local path | Filename | Bytes | SHA-256 | Signing |
|---|---|---|---:|---|---|
| NSIS installer | `frontend\release\0.4.3\SINA Setup 0.4.3.exe` | `SINA Setup 0.4.3.exe` | 186,744,498 | `5CA20FEE303AF46750EECFD0D9874C04607526B1FB37D85F6805812727CF5C13` | NotSigned |
| Portable | `frontend\release\0.4.3\SINA 0.4.3.exe` | `SINA 0.4.3.exe` | 168,443,160 | `29F120A48D5A2D9DC7541CBCE5E417B87199C1DDAF2FDA3AAF72EEA1B8143E28` | NotSigned |

Two superseded candidates were archived, not overwritten:

| Archived artifact | Exact local path | Bytes | SHA-256 |
|---|---|---:|---|
| Installer (r1) | `frontend\release\0.4.3-final-candidate-2026-12-02\SINA Setup 0.4.3.exe` | 186,739,960 | `B942B9377551FA9A2A714E305954E6542429406B2A85BFCC21719A932F2D74D6` |
| Portable (r1) | `frontend\release\0.4.3-final-candidate-2026-12-02\SINA 0.4.3.exe` | 168,424,562 | `F9E2C2F904A98FD6DC5A16D237E84246AECDBBE9BE5DE28183C15C6F2DE05D99` |
| Installer (remediation) | `frontend\release\0.4.3-remediation-candidate-2026-12-02\SINA Setup 0.4.3.exe` | 186,739,615 | `FF4C390F0D28F6E06E69534105579EAFBFFBBC9E4049BDD1A189663148B4BD53` |
| Portable (remediation) | `frontend\release\0.4.3-remediation-candidate-2026-12-02\SINA 0.4.3.exe` | 168,430,381 | `63AB13906829FC255EEFD5005437E5A8D2B6F69FCAA8019217A75DB008A69C5D` |

Hashes were recalculated from these exact local files after the final-candidate
rebuild (webcam capture-time stamping and the IPC-sender guard change). The
superseded remediation-candidate hashes are listed above and were verified
before the rebuild; the earlier 0.4.3 candidate hashes
(`8637214DDEF18BD7B8BC53CEBCD5A29F1A85EBD4332709A53E432A684634A3D4` for
the installer and
`86E0E5A5C55840F2D8B8F48042A33552A9B5E73E6C170A239BA46484DF653E85` for the
portable) were verified and preserved in a separate temporary backup before
rebuilding; they are not reused for these new artifacts.
The installer and portable targets were emitted by electron-builder for
`win32/x64`. The unpacked runtime's user-agent reported
`Electron/45.6.0 Chrome/156.0.8078.114`.

The ASAR contains nine application entries (renderer, main, preload, and
package metadata), with no `node_modules`, test files, or source maps. Python
and engine resources are outside ASAR under `resources/`. No application icon
is configured, so electron-builder used its default Electron icon; package
metadata also has no author field. No antivirus scan, SmartScreen reputation,
or security certification is claimed.

The previous 0.4.2 binaries were not overwritten:

| Historical artifact | Bytes | SHA-256 |
|---|---:|---|
| `frontend\release\SINA Setup 0.4.2.exe` | 155,868,074 | `1E230FB6E36773BC94E8F1A397629FB86EC2570A39E0DFC075B792CC5ACF941A` |
| `frontend\release\SINA 0.4.2.exe` | 140,245,855 | `0777AC6E1ECA88127CCAD3548ADCD78BC21D3AD384F8170DB2492CAF09713956` |

These match the hashes in the preserved
[0.4.2 historical manifest](SINA_0.4.2_RELEASE_MANIFEST.md).

## Acceptance performed

- **Installer:** Silent install to an isolated path containing spaces exited
  0. Two packaged smoke runs passed renderer/preload/IPC, secure defaults,
  local engine health, authenticated simulated telemetry, engine restart/
  shutdown, app exit, and relaunch. Silent uninstall exited 0, removed
  application files, left no process running from the install path, and
  preserved the isolated test user's configuration and logs.
- **Portable:** Original and relocated copies (path contains spaces) both
  passed packaged smoke and a separate lifecycle check. Both returned
  authenticated telemetry (HTTP 200); the application, Python engine, and
  portable launcher exited gracefully, with no orphan processes. The earlier
  uncertain result was not reproduced using no-BOM isolated configuration and
  explicit port/PID tracking; the prior test harness had emitted a UTF-8 BOM
  and polled the wrong port after config reset. No application lifecycle fix
  was needed. One simultaneous smoke run timed out during a CDP restart
  command; its processes exited, and serial repeat passed.
- **Python (r2 candidate):** Fresh run: **785 pytest tests plus 16 subtests**
  passed (webcam timestamp/loss regressions, USB-link gate, banner provenance);
  **383 unittest** tests passed; compileall passed. The bundled Python 3.13.9
  runtime imported NumPy 2.5.5 and OpenCV 5.1.0.
- **Frontend/Electron (final candidate):** TypeScript, Vite/Electron build,
  security policy **5/5** (including the new injected IPC-sender negatives),
  geometry (9/9), simulator (3/3), and backend API (3/3) passed. Full and
  production npm audits both report 0 vulnerabilities.
- **Physical webcam (final candidate):** The ASUS FHD webcam opened on index 0
  through `WebcamFrameSource` and delivered real 640×480 frames at 31.31 fps
  (60 frames, non-blank, monotonic timestamps); the device released cleanly with
  no capture thread left behind. `main.py --webcam 0 --provider mock
  --max-frames 30` exited 0 and reported its distances as SIMULATED. Index 1
  (ASUS IR camera) is not exposed as a colour capture device. No frame was
  written to disk or transmitted; unplug/replug during capture was not driven.
- **OAK-D:** **BLOCKED on link speed, not on device availability.** An OAK-D-S2
  (`184430102190ED0F00`, RVC2, IMX214 4208×3120 + 2× OV7251 640×480) is attached
  and boots in 3.0 s with DepthAI 3.7.1, but it enumerates as `UsbSpeed.HIGH`
  (USB 2.0). The project's own diagnostic refuses to validate depth without a
  USB 3.x link, and the camera manager now refuses to build the stereo branch
  on an unconfirmed link. `main.py --provider oak` exits 0 with
  `depth=oak_stereo (stereo DEPTH UNAVAILABLE: DEPTH_DISABLED)` and
  `distance provenance: UNAVAILABLE=1`. No depth frame, calibration or
  measurement exists. Earlier in the same session the un-gated path looped on
  XLink crashes until killed (see §Defects).
- **Native overlay (final candidate):** The packaged window is frameless,
  layered, topmost and transparent, never takes focus, and settles to exactly
  300×65 physical px (240×52 DIP at 125%). The root background is fully
  transparent, the HUD paints `rgba(23,23,25,0.78)` with
  `blur(24px) saturate(1.9)`, there is no opaque page or horizontal overflow,
  and closing it left zero orphan processes. A ~1.4 s full-screen click-through
  wake animation precedes the settled pill by design.
- **IPC security negatives (final candidate):** The sender guard was extracted
  to `isTrustedIpcSender()` and now rejects a foreign `WebContents` that forged
  the trusted URL, a subframe, an already-navigated frame, a destroyed window, a
  missing baseline, and a malformed sender frame — five of five tests pass, none
  throws. In the packaged app, an injected inline script and a remote script are
  both blocked by CSP, a renderer-initiated navigation to an untrusted origin is
  blocked, and `window.open` is denied. A malicious sender cannot be injected
  into the shipped main process from outside, so that specific path is proven at
  the guard level rather than by a hostile second window.
- **Browser:** Local page verified simulated provenance, OAK-D unavailable
  with zero coverage/no obstacles/no decision, Mock and Monocular simulation,
  Corridor Clear and alert reset, truthful unpublished download state, no
  JavaScript exceptions, and no horizontal overflow at 360, 390, 796, 1280 and
  1920 px. Console network errors were only the absent local engine on
  `127.0.0.1:8765`. No deployment was performed.
- **Audit/package inventory:** Full and production npm audits both 0;
  `npm ls` valid. ASAR has nine application entries and no tests, source maps,
  or `node_modules`; Python/engine resources are present outside ASAR. Runtime
  user agent confirmed Electron 45.6.0 and Chromium 156.0.8078.114.

## Draft release notes (not published)

SINA 0.4.3 Windows x64 candidate with Electron 45, a sandboxed preload bridge,
a local bundled Python runtime, and the browser simulator's honest
simulated/unavailable provenance. The default synthetic scenario is not live
camera input or safety guidance, and a clear path is never a guarantee. A live
USB webcam (ASUS FHD, 640×480) was accepted end-to-end on one machine; the
OAK-D stereo path remains unvalidated because the attached OAK-D-S2 links at
USB 2.0, and no ONNX model weights are bundled. The native HUD was accepted as a transparent,
frameless, always-on-top overlay on a single 125% display. Dependency audits
are clean. The executables are unsigned and this candidate is **for internal
and controlled external testing only**, not public distribution.

## Signing readiness

No certificate was available or used. A future release needs an Authenticode
code-signing certificate issued by a trusted certificate authority (not a
self-signed certificate), a protected signing identity/private key, and an
RFC 3161 timestamp service. Sign with Windows SDK `signtool.exe` or the
approved electron-builder signing integration. Keep credentials only in an
authorized signing service or protected CI secrets (for example the
documented `CSC_LINK`/`CSC_KEY_PASSWORD` inputs); never commit certificate
files or passwords. Verify a signed artifact with:

```powershell
signtool verify /pa /all /v /tw "SINA Setup 0.4.3.exe"
Get-AuthenticodeSignature "SINA Setup 0.4.3.exe"
```

Discovery on 2026-12-02 found no code-signing certificate in
`Cert:\CurrentUser\My` or `Cert:\LocalMachine\My`, and no `signtool.exe` on
`PATH` or under `C:\Program Files (x86)\Windows Kits\10\bin`. Signing was
therefore not attempted; nothing was generated, imported, exported or
purchased, and electron-builder logged `no code signing certificate configured,
signing is skipped` for both targets. Signing, reputation, and verification
remain future work; no signing credentials were requested or exposed.

## Distribution state

The public GitHub release remains `v0.4.0` with no binary assets. There is no
verified public installer or portable download URL. These ignored local
artifacts must not be presented as downloads. No tag, release, upload, push,
commit, merge, or deployment was created.

## Remaining release limitations

1. Obtain a trusted Authenticode certificate plus RFC 3161 timestamping, sign
   both artifacts with SHA-256, re-verify with `signtool verify /pa`, and record
   the new sizes and hashes; do not use a self-signed certificate.
2. Re-run the OAK-D acceptance on a USB 3.x port with a USB 3 data cable (the
   device, not the code, is what blocks depth today), then verify the stereo
   probe before making any measured-depth claim.
3. Exercise multi-monitor, additional DPI scalings, camera unplug/replug and a
   visual review of the overlay over real applications; the current acceptance
   covers one 125% single-display machine and no screenshots.
4. Add application icon/author metadata if required by release policy.
5. Obtain explicit release approval, then publish verified artifacts and
   update the website only after real public asset URLs exist.
