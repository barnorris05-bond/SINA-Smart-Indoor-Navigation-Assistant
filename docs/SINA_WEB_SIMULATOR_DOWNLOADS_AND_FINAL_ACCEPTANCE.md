# SINA — Electron 45 and Windows Candidate Acceptance

| Field | Value |
|---|---|
| Acceptance date | 2026-12-02 |
| Repository | `barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant` |
| Worktree | `C:\Users\Norris\copilot-worktrees\SINA-Smart-Indoor-Navigation-Assistant\barnorris05-bond-reimagined-sniffle` |
| Branch | `barnorris05-bond-web-simulator-acceptance` |
| Build-base HEAD | `9a8bdccab890541049366c0d4c3e5dc20676a939` |
| Worktree state | Modified, uncommitted; no commit, push, release, upload, or deployment |

The artifact-build and packaged smoke-test sections below preserve evidence
from an earlier 0.4.3 candidate. They do not validate the current, newer source
tree. The original 0.4.2 acceptance report is preserved in the collapsed
historical section at the end.

## Current source review and preserved r2 artifacts (2026-12-02)

The current worktree remains on branch
`barnorris05-bond-web-simulator-acceptance` at
`9a8bdccab890541049366c0d4c3e5dc20676a939`, with uncommitted source and
documentation changes. Phase 14 and final-QA changes are newer than the
preserved 0.4.3 r2 release candidate; no current-source Windows package was
built or accepted.

The preserved artifacts were re-hashed and match the supplied r2 baseline:

| Artifact | Exact path | SHA-256 |
|---|---|---|
| Installer | `frontend\release\0.4.3\SINA Setup 0.4.3.exe` | `5CA20FEE303AF46750EECFD0D9874C04607526B1FB37D85F6805812727CF5C13` |
| Portable | `frontend\release\0.4.3\SINA 0.4.3.exe` | `29F120A48D5A2D9DC7541CBCE5E417B87199C1DDAF2FDA3AAF72EEA1B8143E28` |

Packaging is now directed to `frontend\release\development\`, which was
confirmed absent before this change. A packaging-policy test guards the new
target and ensures model weights are excluded. Unreleased source metadata is
`0.4.4-dev.0` for the desktop app and `0.4.4.dev0` for Python; it does not
relabel the preserved 0.4.3 r2 artifacts or claim a public 0.4.4 release. The
preserved r2 files were not rebuilt, renamed, signed, moved, or overwritten.

Current-source verification completed locally:

- Python: **819 pytest tests and 16 subtests passed**; **390 unittest tests
  passed**; `compileall` passed.
- Frontend/Electron: TypeScript and production renderer/main builds passed;
  geometry **9/9**, security **5/5**, simulator **4/4**, telemetry state
  **3/3**, backend API **3/3**, packaging policy **2/2**.
- npm: full and production audits both reported **0 vulnerabilities**.
- CI: workflow YAML syntax parsed successfully; local commands cover the
  Python and frontend test/build steps. GitHub-hosted CI has not run.
- Repository scan: no high-confidence credential signatures were found in
  tracked files. The tracked root `yolo11n.pt` remains an owner decision:
  provenance/license are unverified, it is not selected by default, ignored
  patterns cover future local weights, and packaging excludes model artifacts.

The prior public-site spot checks found the browser simulator visibly marks
generated telemetry `SIMULATED`, reports OAK-D depth `UNAVAILABLE`, and links
only to the official v0.4.0 release page; that release has no downloadable
binary assets. These source changes were not deployed, so the public website
was not revalidated as a consequence of this source-only review.

**Remaining acceptance limits:** authorized model inference, OAK-D stereo
depth (the attached device negotiates USB 2.0), physical unplug/replug,
multi-monitor/DPI acceptance, signing, antivirus/SmartScreen, and a packaged
smoke test of a newly built current-source binary were not performed. No
commit, push, release, upload, or deployment was made.

## 1. Overall verdict

**READY FOR FINAL REVIEW WITH LIMITATIONS.** The 0.4.3 Windows x64 remediation
candidate was rebuilt with Electron 45.6.0. The high `tar` and six moderate
build-chain findings are resolved with tested, narrowly scoped patched-version
overrides; full and production npm audits both report zero findings. The
installer and original/relocated portable builds passed isolated lifecycle
acceptance. The binaries remain unsigned; a later hardware run added physical
USB-webcam acceptance, native-overlay inspection and a visual review of the
idle pill, but OAK-D stereo depth is still unvalidated (the attached device
links at USB 2.0). Do not treat this verdict as public release approval or
represent SINA as a safety-certified mobility aid.

No signing, antivirus scan, SmartScreen verification, OAK-D depth validation,
commit, push, merge, release, upload, or deployment was performed.

## 2. Electron upgrade and support lifecycle

| | Previous 0.4.2 package | Current 0.4.3 candidate |
|---|---|---|
| Electron | 34.5.8 (end-of-life) | 45.6.0 |
| Chromium | Previous package used Electron 34; exact runtime string retained in the historical manifest | 156.0.8078.114 |
| Node.js | Previous package used Electron 34; exact runtime string not recorded | 24.23.0 |
| Windows target | x64 | x64 |

Electron 45.5.0 was the latest stable npm tag when the upgrade was initially
prepared. Electron published stable 45.6.0 on 2026-12-02 (04:18 UTC), and the
package became available from npm during this acceptance pass. The dependency
pin and lockfile now target 45.6.0; its official release notes list Chromium
and Node updates and fixes for moved WebContentsView ownership, shared
textures, Windows menu access-key underlines, and renderer timers. The
Electron package's Node.js engine requirement is >=22.12.0; the project
declaration was raised accordingly.

Electron's [release policy](https://www.electronjs.org/docs/latest/tutorial/electron-timelines)
supports the latest three stable major versions and only the latest minor
release on each supported line. Electron 45.6.0 is the latest official stable
and the current supported minor on the 45 line. The rebuilt package's renderer
user agent verified `Electron/45.6.0 Chrome/156.0.8078.114`.

The version was advanced from unpublished 0.4.2 to 0.4.3 so the pre-existing
0.4.2 artifacts remain intact. Electron Builder 26.18.0's native dependency
rebuild step completed for Electron 45.6.0/x64. The application has no native
Node add-ons; the Python engine/runtime remains an `extraResources` payload.
No unrelated package-wide upgrade or forced audit fix was used.

## 3. Security baseline and migration

The candidate retains the HUD architecture, window geometry, renderer/preload
bridge, engine supervision, camera/provider interfaces, telemetry, controls,
and NSIS/portable packaging.

| Area | Implemented and exercised |
|---|---|
| Renderer privileges | `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`; packaged smoke confirms `window.require` and `window.process` are undefined while the intended `electronAPI` bridge loads. |
| IPC | Every main-process handler checks the trusted top-level `WebContents` and exact trusted renderer URL. Window resize is bounded; configuration patches are sanitized; external URLs are protocol/host allowlisted. |
| Navigation/windows | Unexpected navigation and redirects are prevented. New windows are denied; only approved official SINA release URLs may be sent to the system browser. |
| Permissions | Electron permission request/check handlers deny permissions by default. |
| Content Security Policy | Restricts scripts to self; disallows objects and frames; constrains base URI and form actions. |
| Electron fuses | Config disables RunAsNode, NODE_OPTIONS, and Node inspector CLI flags; enables embedded ASAR integrity validation and loading the app only from ASAR. Builder logs confirm the fuse step ran. Electron 45.6.0 also has `WasmTrapHandlers`; official v45.6.0 fuse documentation lists it enabled by default. The builder's bundled `@electron/fuses@1.8.0` reports this newer fuse as unknown/enabled; it was not disabled or manually modified. |
| Python process | Packaged launch resolves the bundled runtime/engine only, passes a minimal environment, uses argument arrays rather than a shell for process launch/termination, and does not accept a packaged token override from arbitrary environment variables. |
| External content | No remote page is loaded into the privileged window. No Electron `remote` API or renderer Node access is used. |

The packaged smoke test also rejected a `javascript:` external URL, toggled the
mouse-ignore bridge, resized the native window, verified status-change IPC,
restarted/stopped the engine, and confirmed clean app shutdown. Geometry has
9 focused tests. This is not a full native visual acceptance: transparency,
always-on-top, click-through hit-testing, keyboard focus, DPI scaling, and
multi-monitor behavior were not independently verified on physical displays.
The build is not security-certified.

## 4. Dependency audit

Before remediation, `npm audit` reported **7 findings: 1 high and 6
moderate**; `npm audit --omit=dev` reported zero. After remediation, the full
audit and production audit both report **0 vulnerabilities**. The production
audit does not assess Electron embedded in the desktop executable; the packaged
Electron runtime was separately verified by its renderer user agent.

| Finding | Baseline package/version and dependency path | Advisory / exposure | Remediation and final status |
|---|---|---|---|
| High `tar` advisories | `tar@7.5.24`; `electron-builder@26.18.0` → `app-builder-lib@26.18.0` → `tar@^7.5.7`, and `app-builder-lib` → `@electron/rebuild@4.2.1` → `node-gyp@12.4.0` → `tar@^7.5.4` | Seventeen npm advisories: GHSA-25mm-r35j-6hgm, GHSA-mhqm-9wj8-w7r4, GHSA-jmj2-9c5q-vw73, GHSA-hqgx-p3r3-2cfg, GHSA-gvrf-jx37-rjv5, GHSA-6wwr-g865-f46r, GHSA-4pf9-5fpx-xmr6, GHSA-3wwj-8j6r-q339, GHSA-98v3-7xjr-fg83, GHSA-wpwg-r92p-fjjh, GHSA-rgjp-p5j7-w36x, GHSA-qv2w-fc3h-pm27, GHSA-p96f-8xj2-g85p, GHSA-mpg7-vg3p-wc3m, GHSA-ffhw-4r4q-5cwv, GHSA-7c32-79xj-j3jp, GHSA-72fp-85cc-g945. All affected ranges include 7.5.24: ranges are below 8.0.0 (some with lower bounds >=7.0.0, >=7.5.0, >=7.5.5, or >=7.5.22), except GHSA-7c32-79xj-j3jp, which is below 8.0.2. First patched versions are 8.0.0 or 8.0.2. These cover archive parsing, symlink containment, extraction hangs, and resource exhaustion. | `tar@8.0.5` override exceeds every advisory's first patched version; Node >=22 requirement is satisfied by the project minimum (>=22.12) and build Node 24.21. CJS `create`/`extract` compatibility was exercised and the Windows package build passed. Both resolved parent paths now use 8.0.5; final audit: resolved. |
| Six moderate build-chain findings | `minimatch@10.2.6` under app-builder-lib and `minimatch@9.0.9` under `@electron/universal@2.0.3`; audit also aggregated affected parents `app-builder-lib`, `dmg-builder`, `electron-builder-squirrel-windows`, `@electron/universal`, and `electron-builder` | GHSA-g3hv-75wg-m249: `>=7.0.0, <11.0.1` (patched 11.0.1), globparts amplification; GHSA-c859-jr93-m5j4: `>=7.4.0, <=11.0.7` (patched 11.0.8), escape output mismatch. `npm audit fix` proposed electron-builder 25.1.0, a major downgrade; it was not used. | Range-scoped overrides map `minimatch@^10.2.5` and `minimatch@^9.0.3` to `11.0.10`. The CJS `Minimatch` class and matching API were exercised; unaffected minimatch 3.x/5.x consumers remain on their compatible versions. Final audit: resolved. |

These are build-time dependencies, not runtime dependencies of SINA. The
packaged ASAR contains nine application files and no `node_modules`. The
Windows x64 build downloads Electron as ZIP, selects NSIS/portable rather than
tar targets, and has no native Node add-ons; the `tar` extraction paths are
therefore not exercised by this particular build. `app-builder-lib` uses
minimatch during packaging; the override was exercised by the actual build.
The vulnerable tar extraction behavior would matter if a build path processed
an attacker-controlled tar archive, so this is a build-chain risk rather than
an issue dismissed solely because the package is a dev dependency. No tar or
minimatch code ships in SINA. The final tree was clean-installed, `npm ls`
reported a valid tree, a benign tar create/extract check passed, and no
`npm audit fix --force`, blanket major upgrade, or audit suppression was used.

## 5. Windows artifacts and acceptance

The final outputs are in the ignored local directory
`frontend\release\0.4.3\`. Both files were rebuilt by `npm run dist` for
`win32/x64`. This build is identified as
`0.4.3-remediation-candidate-2026-12-02`; the product version remains 0.4.3.

| Distribution | Exact local path | Filename | Bytes | SHA-256 | Signing |
|---|---|---|---:|---|---|
| Installer | `C:\Users\Norris\copilot-worktrees\SINA-Smart-Indoor-Navigation-Assistant\barnorris05-bond-reimagined-sniffle\frontend\release\0.4.3\SINA Setup 0.4.3.exe` | `SINA Setup 0.4.3.exe` | 186,739,615 | `FF4C390F0D28F6E06E69534105579EAFBFFBBC9E4049BDD1A189663148B4BD53` | NotSigned |
| Portable | `C:\Users\Norris\copilot-worktrees\SINA-Smart-Indoor-Navigation-Assistant\barnorris05-bond-reimagined-sniffle\frontend\release\0.4.3\SINA 0.4.3.exe` | `SINA 0.4.3.exe` | 168,430,381 | `63AB13906829FC255EEFD5005437E5A8D2B6F69FCAA8019217A75DB008A69C5D` | NotSigned |

Artifact timestamps: installer `2026-12-02T12:09:27.2245508+05:30`;
portable `2026-12-02T12:15:02.1395657+05:30`. SHA-256 values were recalculated
from these exact files after the final build. Authenticode reported
`NotSigned`. The previous 0.4.3 candidate hashes were preserved in a verified
temporary backup before rebuilding: installer `8637214DDEF18BD7B8BC53CEBCD5A29F1A85EBD4332709A53E432A684634A3D4`;
portable `86E0E5A5C55840F2D8B8F48042A33552A9B5E73E6C170A239BA46484DF653E85`.
Installer metadata has no configured application icon (electron-builder used
its default Electron icon) and package author metadata is missing. The ASAR
contains nine application entries and no source maps, test files, or
`node_modules`; the Python 3.13.9 runtime and engine are separate resources.
The packaged Python imports NumPy 2.5.5 and OpenCV 5.1.0. The 0.4.2 installer
(155,868,074 bytes,
`1E230FB6E36773BC94E8F1A397629FB86EC2570A39E0DFC075B792CC5ACF941A`) and
portable executable (140,245,855 bytes,
`0777AC6E1ECA88127CCAD3548ADCD78BC21D3AD384F8170DB2492CAF09713956`) remain
unchanged and match the preserved historical manifest.

- **Installer — PASS:** Silent install to an isolated temporary directory
  containing spaces exited 0. Two packaged smoke runs passed: renderer/preload,
  `electronAPI`, absent renderer `require`/`process`, unsafe URL denial,
  bounded resize/click-through IPC, engine healthy state, authenticated
  simulated telemetry, engine restart/stop, app shutdown, and relaunch.
  Silent uninstall exited 0, removed application files, left no app process,
  and preserved the isolated test user's configuration and engine logs.
- **Portable — PASS:** The final executable was tested from its original
  release path and from a copied path containing spaces. Both reached a
  healthy engine, returned authenticated telemetry (HTTP 200), and closed
  gracefully. Original-path PIDs were launcher 29992, Electron 22092, engine
  30680; startup 71.4 s and shutdown 5.36 s. Relocated PIDs were launcher
  31708, Electron 10528, engine 31300; startup 64.2 s and shutdown 4.36 s.
  In both runs every tracked process exited and no process remained under the
  extraction directory. Packaged smoke passed for each copy; one concurrent
  run timed out during a CDP restart command, and the relocated smoke passed
  when rerun serially.
- **Relocation investigation:** The earlier shutdown uncertainty was not
  reproduced with isolated, no-BOM configuration files and explicit telemetry
  ports/PID tracking. The prior temporary harness had written a UTF-8 BOM,
  causing the app to reject/reset its test configuration and the harness to
  poll the wrong port. No application lifecycle change was justified.
  One simultaneous portable smoke run timed out during a CDP restart command;
  it left no processes, and the same relocated smoke passed when rerun
  serially.
- **Not tested:** Interactive NSIS wizard, upgrade over a real existing
  installation, antivirus/SmartScreen, or native visual hit-testing. No
  existing installation or real user data was modified.

## 6. Python engine validation

The full Python suite passed in a fresh temporary Python 3.13.15 environment:
**774 tests and 16 subtests**. `unittest discover` passed **379 tests**, and
`compileall` completed successfully. These test dependencies were kept out of
the global interpreter, project `.venv`, and bundled runtime. The rebuilt
package's own Python 3.13.9 runtime imported NumPy 2.5.5 and OpenCV 5.1.0.
Installer and both portable smoke runs started the bundled engine, received
authenticated simulated telemetry, restarted/stopped the engine, and verified
shutdown. No Python engine source changed in this remediation.

## 7. Web simulator and download regression

`npm run dist` completed the renderer TypeScript check (`tsc --noEmit`), Vite
production build, Electron build, and NSIS/portable packaging. Focused tests
passed: security 3/3, window geometry 9/9, simulator 3/3, backend API 3/3.

The local Vite site was opened in the browser after the candidate build. At a
796 px viewport, document `scrollWidth` was 781 px (no horizontal overflow).
An error/unhandled-rejection listener observed no browser errors during the
interactive checks. They confirmed:

- Default sample data is explicitly `SIMULATED` and attributed to the
  in-browser simulator.
- Selecting OAK-D shows `UNAVAILABLE`, no navigation decision, no tracked
  obstacles, and explains that a camera is not connected.
- Returning to mock mode gives simulated data; switching to Corridor Clear
  yields `CONTINUE`, no tracked obstacles, and an empty alert history.
- Provider/scenario controls retain the explanation that the browser does not
  run monocular inference or physical OAK-D hardware.
- The Windows card identifies 0.4.3 as local/unpublished and links only to the
  official v0.4.0 release page, not to a fabricated binary URL.
- Monocular produces explicitly simulated sample data; switching from an
  active scenario to Corridor Clear clears the old alert sequence and leaves
  no tracked obstacles.

The earlier 0.4.2 acceptance recorded a broader viewport matrix; that matrix
and mobile-device testing were not repeated in this pass. This was a local
browser check, not a production deployment or a claim that the public site has
been updated. No physical OAK-D/camera test was performed.

## 8. Public distribution, signing, and signing readiness

The last verified public release is
[v0.4.0](https://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant/releases/tag/v0.4.0),
with no attached binaries; there is no verified public 0.4.3 download URL.
The candidate files are ignored local build outputs. No public release,
upload, or deployment was performed.

The binaries are unsigned. A future release needs a trusted-CA Authenticode
code-signing certificate (not a self-signed certificate), a protected signing
identity/private key, and an RFC 3161 timestamp service. Use Windows SDK
`signtool.exe` or the approved electron-builder integration. Store credentials
only in an authorized signing service/protected CI secrets (for example
`CSC_LINK`/`CSC_KEY_PASSWORD`); never commit certificate files or passwords.
Verify a signed artifact with `signtool verify /pa /all /v /tw <file>` and
`Get-AuthenticodeSignature <file>`. None of these signing steps was performed.

## 9. Results, changed files, and remaining blockers

| Test | Result | Evidence |
|---|---|---|
| npm audit | **PASS** | Full audit: 0 findings; `tar@8.0.5`, affected `minimatch` ranges at 11.0.10 |
| Production audit | **PASS** | `npm audit --omit=dev`: 0 findings; packaged Electron assessed separately |
| Electron security | **PASS (focused)** | Security-policy tests 3/3; packaged smoke verified sandbox/no Node exposure, valid preload/IPC, unsafe URL denial and Electron fuses. Malicious IPC-sender rejection was not separately injected. |
| TypeScript | **PASS** | `tsc --noEmit` in final `npm run dist` |
| Vite | **PASS** | Final production renderer build completed |
| Simulator | **PASS — 3/3** | Mock/monocular simulated provenance; OAK-D unavailable, zero coverage, no obstacles/decision; alert reset |
| Backend API | **PASS — 3/3** | Public-origin simulator fallback, explicit bridge, loopback development connection |
| Python | **PASS** | Isolated Python 3.13.15: pytest 774 + 16 subtests, unittest 379; compileall exit 0 |
| Electron geometry | **PASS — 9/9** | Focused geometry suite |
| Installer | **PASS** | Isolated spaced-path install; renderer/preload/IPC/engine/telemetry/restart/shutdown/relaunch; uninstall exit 0; test config/logs preserved |
| Portable | **PASS** | Final original-path portable smoke and lifecycle checks; authenticated telemetry and clean shutdown |
| Relocation | **PASS** | Copy in a spaced path; healthy engine, authenticated telemetry, packaged smoke and lifecycle checks |
| Shutdown/process cleanup | **PASS** | Original and relocated launcher, Electron, and engine exited; no orphan processes |
| Browser | **PASS** | Local simulator/OAK-D/download checks; no console errors, horizontal overflow, or fabricated download links |
| Responsive | **PASS (limited)** | No horizontal overflow at 796 px; mobile/full viewport matrix not repeated |
| Packaged runtime | **PASS** | Electron 45.6.0 / Chromium 156.0.8078.114; ASAR excludes tests/maps/node_modules; Python 3.13.9 imports verified |
| Signing / antivirus / SmartScreen | **NOT TESTED** | Both artifacts are `NotSigned`; no certificate, scan, or reputation check |
| Native transparency/click-through/DPI/multi-monitor | **NOT TESTED** | Automated bridge toggles passed; physical display/hit-testing acceptance not performed |
| Physical webcam | **PASS** (later run) | ASUS FHD index 0: 640×480 at 31.31 fps, clean release, no thread/handle leak, no frame persisted |
| OAK-D stereo depth | **BLOCKED** | OAK-D-S2 detected and boots, but `UsbSpeed.HIGH` (USB 2.0); stereo refused, depth reported UNAVAILABLE |
| Native overlay | **PASS (structural + visual)** | Live window: frameless, layered, transparent, topmost, 240×52 DIP (300×65 px at 125%), no white rectangle, visually reviewed over one app window |

Prior SINA worktree changes remain in `README.md`, `docs/WINDOWS_USER_GUIDE.md`,
`frontend/electron/engineSupervisor.ts`, `frontend/electron/main.ts`,
`frontend/index.html`, `frontend/package.json`, `frontend/package-lock.json`,
and the simulator, HUD, telemetry, and style files listed in `git status`.
This remediation updated `frontend/package.json` with tested range-scoped
overrides, regenerated `frontend/package-lock.json` from the current manifest,
and updated this report and the 0.4.3 release manifest. No application
lifecycle/security source changes were needed. The 0.4.2 manifest is
historical and preserved. No installer or portable executable is tracked.

Remaining public-release limitations are unsigned binaries, missing app
icon/author metadata, no verified download assets, and untested physical camera
and native overlay behaviors. There is no antivirus/SmartScreen result,
security certification, physical OAK-D validation, or real-world
mobility-safety validation.

**Public distribution: No.** The candidate is ready for internal final review
only. Public distribution requires explicit approval, trusted Authenticode
signing with timestamp verification, release asset upload, and whatever
physical hardware/native-overlay acceptance the organization requires. No
release, upload, push, commit, tag, or deployment was created.

## 10. Exact next action

**Review and approve the unsigned remediation candidate; before any public
release, obtain trusted code signing and complete physical camera/overlay
acceptance, then publish verified artifacts and update the download link.**

---

<details>
<summary>Historical 0.4.2 acceptance report — superseded by the current findings above</summary>

The following section is retained as the original 0.4.2 record and must not be
used as the current Electron/security verdict.

## 1. Verdict

**READY FOR FINAL REVIEW WITH LIMITATIONS.** The 0.4.2 x64 NSIS installer and
portable executable were built and exercised locally, including installed
launch, engine telemetry, clean shutdown, relaunch, uninstall, and portable
relocation. The local browser simulator correctly distinguishes simulated
data from unavailable OAK-D input. Nothing has been published, uploaded,
pushed, or deployed.

This is **not a public-release approval**: the binaries are unsigned and
unpublished, the bundled Electron runtime has unresolved npm audit findings,
and physical camera/OAK-D acceptance has not occurred.

## 2. Worktree and repository identity

Work was performed only in the isolated worktree above. The requested
canonical checkout `C:\Users\Norris\Projects\SINA-Smart-Indoor-Navigation-Assistant`
and stale clone `C:\Users\Norris\SINA-Smart-Indoor-Navigation-Assistant` were
not used or modified. `origin` is
`https://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant.git`.
The source worktree is modified and uncommitted; release binaries are in the
gitignored `frontend/release/` directory. No commit, push, merge, or destructive
Git operation was performed.

## 3. Web simulator, OAK-D, and UI

The browser simulator initializes with the `approaching_person` sample and
labels its synthetic depth, coverage, and obstacle values as `SIMULATED`.
Selecting OAK-D displays `UNAVAILABLE`, zero depth coverage, no tracked
obstacles, and no navigation decision, with an explanation that no camera is
connected. Returning to Mock or changing to Corridor Clear replaces the old
alert sequence; the clear corridor shows simulated `CONTINUE` and no tracked
obstacles. Browser decisions are labelled illustrative, not navigation or
safety guidance.

The local Vite page was exercised in the browser canvas. At **1280×720**,
`document.scrollWidth` was 1265 px (no horizontal overflow), and the rendered
interactive controls had no unlabeled buttons/links. The premium dark,
ambient/spatial HUD presentation remained intact. The preceding acceptance
work recorded a responsive matrix at 1920×1080, 1600×900, 1366×768, 1024×768,
768 px, 520 px, 390 px, and 360 px; that full matrix was not repeated during
this continuation. No physical mobile-device test was performed.

The Windows card says 0.4.2 is prepared locally but unpublished and links only
to the official current release page, which has no assets. It offers no fake
installer or portable download URL. The public website was not redeployed;
production is not claimed to contain these changes.

## 4. Windows packaging and artifacts

`cd frontend; npm run dist` completed successfully with Electron 34.5.8 and
electron-builder 26.18.0. `frontend/package.json` now sets `publish: null`,
keeps `--publish never`, and packages only the renderer and Electron main/
preload outputs. The packaged ASAR contains the application files and excludes
the test bundles generated by the focused test scripts.

| Distribution | Exact local path | Filename | Size | Architecture | SHA-256 |
|---|---|---|---:|---|---|
| Installer | `frontend\release\SINA Setup 0.4.2.exe` | `SINA Setup 0.4.2.exe` | 155,868,074 bytes (148.6 MiB) | x64 app payload | `1E230FB6E36773BC94E8F1A397629FB86EC2570A39E0DFC075B792CC5ACF941A` |
| Portable | `frontend\release\SINA 0.4.2.exe` | `SINA 0.4.2.exe` | 140,245,855 bytes (133.8 MiB) | x64 app payload | `0777AC6E1ECA88127CCAD3548ADCD78BC21D3AD384F8170DB2492CAF09713956` |

Both files are non-zero and their hashes were computed from the final local
artifacts. The installer/portable bootstrap stubs are PE32; the unpacked
`SINA.exe` and bundled Python executable are PE32+ x64. The package includes
Python 3.13.9, NumPy, OpenCV, `pyttsx3`, and Python engine source. No ONNX
weights are included; no bundled model-backed camera claim is made. The exact
manifest, build source caveat, and release-note draft are in
[`docs/releases/SINA_0.4.2_RELEASE_MANIFEST.md`](releases/SINA_0.4.2_RELEASE_MANIFEST.md).

## 5. Installer and portable acceptance

- **Installer:** Silent NSIS installation into an isolated temporary directory
  exited 0 and produced the executable, `app.asar`, bundled Python, and engine
  entry point. The installed app renderer loaded (`SINA Notch`, exposed
  `electronAPI`), the engine reached `healthy`, and `/telemetry` returned a
  simulated scenario frame. Closing the app stopped the bridge. Relaunch
  reached `healthy` again. Silent uninstall exited 0, removed program files,
  and left user logs in the separate user-data directory.
- **Portable:** Copied and launched without installation from a path with
  spaces; it rendered the HUD, started the bundled engine, emitted simulated
  telemetry, and shut down. The executable was then moved to another path with
  spaces and relaunched successfully. That run reached `healthy`; the bridge
  stopped after the close action.
- **Not tested:** Interactive NSIS wizard presentation, upgrade over an
  existing installation, system-wide installation, or SmartScreen behavior.
  No existing SINA installation or settings were modified.

The installation and portable tests ran with isolated `LOCALAPPDATA` paths,
without relying on repository files. Native overlay transparency, click-
through, always-on-top behavior, display scaling, and actual visual hit-testing
were not independently accepted.

## 6. GitHub distribution

The latest published release is
[v0.4.0](https://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant/releases/tag/v0.4.0),
published 2026-07-09, with **zero assets**. The remote tag inventory contains
only `v0.4.0`; there is no `v0.4.2` tag/release and no verified public EXE
asset URL. The official page link in the web UI is verified, but it is not a
binary download.

Suggested release title and description are in the manifest. Creating a tag
or release, uploading the artifacts, updating public asset URLs, and deploying
the site all remain pending explicit approval. The local executables are
gitignored and were not added to the repository.

## 7. Security and npm audit

`npm audit` reported **8 findings: 6 moderate, 2 high**. `npm audit --omit=dev`
reported zero vulnerable production dependencies. No dependency update or
force-fix was applied.

- Direct dev dependency **Electron 34.5.8** has an aggregated high-severity
  finding and numerous Electron advisories; the audit fix candidate is
  **45.5.0**, a major upgrade. Electron is packaged into the desktop app, so
  the finding is relevant to the Windows distribution even though it is
  excluded from the web renderer's production dependency audit.
- Transitive **extract-zip** is high severity (symlink path traversal and
  arbitrary file write advisories; affected through `<=2.0.1`).
- The six moderate package findings are in the `electron-builder`,
  `app-builder-lib`, `dmg-builder`, `electron-builder-squirrel-windows`,
  `@electron/universal`, and `minimatch` build chain. The audit's proposed
  changes include major/downgrade moves and need compatibility review.

The current package is **not security-cleared**. Review the referenced audit
advisories and update/rebuild/test Electron and the builder toolchain before
public distribution. Both Windows executables are **NotSigned**; no antivirus
scan or SmartScreen reputation is claimed. The build also used Electron's
default icon because no application icon is configured.

## 8. Test results

| Test | Result | Evidence |
|---|---|---|
| Renderer / Vite | **PASS** | Production Vite build completed during `npm run dist`; generated renderer assets are in `app.asar`. |
| TypeScript | **PASS** | `tsc --noEmit` completed during the production renderer build. |
| Simulator | **PASS** | 3/3 tests: simulated provenance, OAK-D unavailable with no synthetic obstacles, and alert reset. |
| Backend API | **PASS** | 3/3 tests: public-origin simulator fallback, explicit bridge, and loopback development connection. |
| Electron geometry | **PASS** | 9/9 geometry tests. |
| Python compile / imports | **PASS** | Bundled Python 3.13.9 `compileall` passed; NumPy 2.5.5, OpenCV 5.1.0, and `pyttsx3` imported. |
| Full Python test suite | **NOT TESTED** | The available system interpreter has no `pytest`; prior attempt to provision an isolated test environment timed out connecting to PyPI. The previous report's 774 tests + 16 subtests is historical evidence, not a result of this continuation. |
| Electron package build | **PASS** | NSIS and portable targets produced successfully; ASAR/runtime contents inspected. |
| Installer install/launch | **PASS** | Isolated silent install, renderer/engine/telemetry, close, relaunch, and silent uninstall; user logs remained outside install directory. |
| Portable | **PASS** | Standalone launch and move/launch from another path with spaces; renderer, engine, simulated telemetry, shutdown. |
| Browser simulator | **PASS** | Local Vite page at 1280×720; default mock, OAK-D unavailable state, Mock return, Corridor Clear, and alert reset inspected. |
| Responsive / accessibility spot check | **PASS (limited)** | At 1280×720 no horizontal overflow; zero unlabeled interactive controls. Earlier viewport matrix is recorded above but was not repeated. |
| Public asset link | **PASS (honest unavailable state)** | Link resolves to the current official v0.4.0 release, verified with `gh`; that release has no assets. |
| Physical camera/OAK-D/mobile | **NOT TESTED** | No physical hardware test was performed. |

## 9. Files changed

Modified:

- `README.md`
- `docs/WINDOWS_USER_GUIDE.md`
- `frontend/package.json`
- `frontend/src/App.tsx`
- `frontend/src/components/AriaAnnouncer.tsx`
- `frontend/src/components/ExpandedPanel.tsx`
- `frontend/src/hooks/useBackendTelemetry.ts`
- `frontend/src/services/simulator.ts`
- `frontend/src/styles/notch.css`
- `frontend/src/styles/sina.css`
- `frontend/src/types/notch.ts`

Added:

- `docs/releases/SINA_0.4.2_RELEASE_MANIFEST.md`
- `frontend/test/backendApi.test.mjs`
- `frontend/test/simulator.test.mjs`
- `docs/SINA_WEB_SIMULATOR_DOWNLOADS_AND_FINAL_ACCEPTANCE.md` (this report)

Electron `main.ts`, `preload.ts`, engine supervisor, Python engine source,
camera/OAK-D source, and runtime dependency manifests were not changed.

## 10. Artifacts created

Two ignored local EXEs in `frontend\release\`: the verified installer and
portable launcher listed in Section 4. They are local build outputs, not Git
changes or public downloads. The unpacked `win-unpacked` build is also local
and gitignored.

## 11. Remaining blockers and limits

1. Electron 34.5.8 audit findings affect the packaged desktop runtime; resolve
   or formally accept them before release and regenerate/retest artifacts.
2. No code signing or SmartScreen/antivirus verification; both artifacts are
   unsigned.
3. There is no public v0.4.2 release or binary asset. Users cannot download
   these local artifacts from the website.
4. No ONNX model weights are bundled. Physical webcam/OAK-D, metric depth,
   mobile devices, assistive-device use, multi-monitor, and DPI behavior remain
   untested.
5. Full Python unit suite is blocked by the missing `pytest` environment.
6. Interactive installer wizard, upgrades, native overlay hit-testing, and
   production website deployment were not tested/performed.

## 12. Publication checklist

Pending explicit human approval: review the dirty worktree diff; decide on the
Electron/builder security update and code signing; approve a clean source
revision; then create the intended release/tag, upload the verified files and
manifest, verify live asset URLs, update website links, and deploy. None of
these publication actions has been performed.

## 13. Single next action

**Review and approve a patched Electron/toolchain upgrade before publishing
these unsigned 0.4.2 artifacts.** A new package build and acceptance run will
be required after any dependency change.

</details>
