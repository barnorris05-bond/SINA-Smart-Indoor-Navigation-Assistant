# SINA 0.4.4 — Final Remediation and Push-Readiness Report

Date: 2026-12-09
Repository: `SINA-Smart-Indoor-Navigation-Assistant`
(`https://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant`)

Verdict: **READY FOR FINAL PUSH WITH THE DOCUMENTED USB 3.0/OAK-D HARDWARE LIMITATION**

This report covers the second, project-wide pass. The earlier acceptance run is
recorded in `docs/SINA_0.4.4_Final_Release_Acceptance_Report.md` and was not edited.

---

## 1. Project overview

SINA is an offline-first indoor navigation assistant. A Python engine reads a
camera (OAK-D or USB webcam), runs perception and depth, and publishes telemetry
over a loopback bridge. An Electron + React HUD renders a transparent,
always-on-top "notch" overlay and controls the engine through IPC.

## 2. Version

`0.4.4-dev.1` in `frontend/package.json` and `frontend/package-lock.json`;
`0.4.4.dev1` in `pyproject.toml` (PEP 440 form of the same version). No release
version was invented and no tag was created.

## 3. Commit under test

| Item | Value |
|---|---|
| Branch | `main` |
| HEAD | `a57bbe927ee82e042ca59e37cb67c3bc28aecbe4` (`fix(hud): synchronize live camera diagnostics and clean packaging`) |
| Upstream | `origin/main` at `615799a3baa4c0a52937313ccb773d2012ba32a5` (local is 1 ahead) |
| Worktree | clean at start except the pre-existing untracked `.agents/` |

All work in this pass is uncommitted, on top of `a57bbe9`.

## 4. Implemented changes

1. **CSP follows the configured telemetry port** (`frontend/electron/main.ts`).
2. **Camera WebSocket retries quickly until its first status**
   (`frontend/src/hooks/useCameraStatus.ts`).
3. **`closeApp` acknowledges before quitting** (`frontend/electron/main.ts`).
4. **Engine health check has a hard deadline and no pooled sockets**
   (`frontend/electron/engineSupervisor.ts`).
5. **OAK depth never degrades to simulated values**
   (`depth/provider_factory.py`) with a regression test.
6. **Dependency advisory closed** by `overrides.glob = 14.0.9`
   (`frontend/package.json`, lockfile).
7. **CI corrected** (`.github/workflows/ci.yml`): production audit gate,
   high/critical gate, camera-diagnostics suite, `workflow_dispatch`.
8. **Packaged smoke test made usable** (`frontend/test/packagedSmoke.mjs`,
   `npm run test:packaged-smoke`): restart polling, CSP port assertion,
   `closeApp` acknowledgement.
9. **Version and copy consistency**: `pyproject.toml` version, web HUD release
   copy, `CameraStatusIndicator` header comment.

## 5. Bugs discovered and fixed

| # | Root cause | Fix | Proof |
|---|---|---|---|
| 1 | The document CSP pinned `connect-src` to `127.0.0.1:8765/8766`. Any other `telemetryPort` was blocked, so the renderer fell back to its in-browser simulator while the camera chip still read the real bridge. The panel then printed `Last frame … camera SIMULATED` for a live USB camera. | CSP is built from `configManager.getConfig().telemetryPort` on each main-frame response. | Packaged HUD with port 18797/18800 now prints `Last frame … camera CONNECTED`; `packagedSmoke` asserts the renderer can reach the configured port (`CSP_PORT_ALLOWED=…`). |
| 2 | `useCameraStatus` applied its 16 s drop-out backoff to the first connection attempt, which happens before the engine's camera bridge listens. The HUD showed `Camera offline` for many seconds after startup. | Backoff capped at 2 s until the first status arrives; 16 s only after a working connection drops. | First HUD read after launch now shows `Camera · USB, 27 fps` (was `Camera offline`). |
| 3 | `notch:close` called `app.quit()` inside the handler, so the renderer's `invoke` promise never settled. | Reply `{success:true}` first, quit on `setImmediate`. | `packagedSmoke` asserts the acknowledgement and then observes a clean exit. |
| 4 | `checkHealth` relied on the socket `timeout` option and reused Node's keep-alive agent, so a health probe could wait on a socket whose peer had exited. | `agent: false`, `Connection: close`, 2.5 s hard deadline, single-settle guard. | Engine restart measured at 1.25 s (probe) and passes in `packagedSmoke`. |
| 5 | `provider_factory` returned `MockDepthProvider` when an OAK backend had no reachable CameraManager — simulated distances next to a real camera. | Returns `NullDepthProvider` (UNAVAILABLE) and logs the reason. | `tests/integration/test_oak_compatibility.py::test_factory_reports_unavailable_when_oak_manager_is_missing`. |
| 6 | `npm audit` reported 10 moderate advisories (`glob ≤ 14.0.5` via `@electron/asar`), which failed the CI moderate gate on every push. | `overrides.glob = "14.0.9"` satisfies `@electron/asar`'s `^14.0.2`; no downgrade, no major bump. | `npm audit` → `found 0 vulnerabilities`; full build and both installers produced. |
| 7 | CI did not run the camera-diagnostics suite, and its single moderate audit gate could not pass with dev-only advisories. | Split gates (production moderate, all-dependency high/critical) and added `npm run test:camera-diagnostics`. | Workflow file reviewed; suite passes locally (9 tests). |
| 8 | `packagedSmoke.mjs` awaited an IPC promise through CDP `awaitPromise` (unreliable) and awaited `closeApp` (never resolved). | Polls the captured restart result; asserts the close acknowledgement. | `RESULT=PASS …` on win-unpacked, installed app and portable. |

## 6. Architecture and integration status

Camera → perception → depth provider → telemetry → Python bridge → IPC →
Electron → React HUD was exercised end to end in the packaged application, not
only in unit tests. Live webcam frames reached the HUD with `camera_status:
CONNECTED`, `camera_provenance: REAL`, and the HUD's live and historical camera
lines agreed.

## 7. Test commands and results

Python (`.venv`, CPython 3.13.15):

```
python -m pytest -q                     -> 954 passed, 16 subtests passed
python -m unittest discover -s tests -t . -> Ran 391 tests ... OK
python -m compileall -q app audio camera config depth evaluation gui \
       navigation simulation utils vision ipc main.py run_sina_notch.py -> 0
```

Python 3.10.21 (isolated `uv` venv, `requirements-dev.txt`):

```
python -m pytest -q                     -> 954 passed, 16 subtests passed
python -m unittest discover -s tests -t . -> OK
```

Frontend (`frontend/`):

```
npm run typecheck            -> 0
npm run test:geometry        -> 9 passed
npm run test:security        -> 5 passed
npm run test:simulator       -> 4 passed
npm run test:telemetry-state -> 3 passed
npm run test:backend-api     -> 3 passed
npm run test:camera-diagnostics -> 12 passed
npm run test:packaging-policy   -> 4 passed
npm run build                -> exit 0
```

Packaged smoke (`npm run test:packaged-smoke`, three targets):

| Target | Result |
|---|---|
| `release/development/win-unpacked/SINA.exe` | PASS |
| Installed app, isolated temporary directory | PASS |
| `release/development/SINA 0.4.4-dev.1.exe` (portable) | PASS |

Each run verified: `electronAPI` present, no `require`/`process` in the
renderer, transparent root background, HUD mounted without horizontal overflow,
CSP blocks inline and remote scripts, navigation and popups blocked, no generic
IPC bridge, engine healthy with a bundled local process, valid telemetry frame
received from the configured loopback bridge, engine restart, `closeApp`
acknowledgement, clean exit, user config and engine log persisted.

Not run: GitHub Actions on this commit (nothing was pushed), physical OAK-D
acceptance, and a per-machine (elevated) installer install.

## 8. CI status

The workflow was corrected but not executed, because the commit was not pushed.
The last remote run (`615799a`, 2026-12-04) passed. The current tree would have
failed the old moderate audit gate; it now passes both new gates locally
(`npm audit --omit=dev` and `npm audit --audit-level=high` both exit 0).

## 9. Security audit

```
npm audit              -> found 0 vulnerabilities
npm audit --omit=dev   -> found 0 vulnerabilities
uvx pip-audit -r requirements.txt     -> No known vulnerabilities found
uvx pip-audit -r requirements-dev.txt -> No known vulnerabilities found
```

Electron protections unchanged: `contextIsolation: true`, `nodeIntegration:
false`, `sandbox: true`, fuses (`runAsNode` off, `onlyLoadAppFromAsar` on),
trusted-sender checks on every IPC handler, navigation and window-open denial,
permission handlers deny by default. The camera bridge stays loopback-only with
Host/Origin guards and no authentication by design (documented in
`ipc/bridge.py`); it was not weakened or broadened.

## 10. Development build

`npm run build` (renderer + Electron main/preload) exits 0; `tsc --noEmit`
reports no errors.

## 11. Packaged build

`npx electron-builder --win --publish never` exits 0. Output stays in
`frontend/release/development/`; `frontend/release/` is untracked
(`git ls-files frontend/release` → 0 files).

## 12. Installer validation

Silent install into an isolated temporary Windows directory:

```
"SINA Setup 0.4.4-dev.1.exe" /S /D=<temp-dir>
-> exit 0
```

- Installed tree contains `SINA.exe`, `Uninstall SINA.exe`, `resources\{app.asar,
  engine, python, elevate.exe}`.
- 0 `__pycache__`/`*.pyc` files under `resources\engine` and `resources\python`.
- The installed app launched `…\resources\python\python.exe …\resources\engine\main.py`
  (bundled runtime, not the system Python), bridge listening on 8766 and the
  configured telemetry port.
- Full packaged smoke test passed against the installed executable.
- Graceful quit left no `SINA.exe` and no `python.exe` processes.
- `Uninstall SINA.exe /S` removed the install directory and the Start Menu
  shortcut; `%LOCALAPPDATA%\SINA-Notch` (user config and logs) was retained.

## 13. Portable validation

`SINA 0.4.4-dev.1.exe` launched from the release directory, extracted, started
the bundled engine, passed the full packaged smoke test, and exited cleanly with
no leftover processes or listeners.

## 14. Camera acceptance

Packaged `win-unpacked` build, real USB webcam at index 0:

| Step | Observed |
|---|---|
| Startup | chip `Camera · USB`, `Camera: Camera · USB, 27 fps, CAP_MSMF · 640×360 · 30 fps negotiated` |
| Expanded panel | `Live camera: CONNECTED`, `Last frame 19:23:56 · camera CONNECTED`, `27 fps` |
| `POST /camera/stop` | `200 {"success":true,"status":"DISCONNECTED"}` → chip `No camera`, panel `Live camera: DISCONNECTED` |
| `POST /camera/start` | `200 {"success":true,"status":"CONNECTED"}` → chip `Camera · USB`, panel `Live camera: CONNECTED` |
| Quit | app exited within 4 s, exit code 0, no orphan processes |

Synthetic mode was also exercised: the engine refuses `/camera/start` with
`this run has no live camera (synthetic source)`, and the HUD reports
`SIMULATED` rather than a false camera.

## 15. Depth-provider acceptance

- `mock` → `provenance: SIMULATED`, `distance_provenance: SIMULATED`.
- `monocular` → `ESTIMATED` (software path, no model download).
- `oak` without DepthAI → provider construction succeeds, every measurement
  `UNAVAILABLE`, `RuntimeError: DepthAI is not installed…` on device start.
- `oak` with DepthAI 3.7.1 installed → 41 OAK tests pass; no device is present,
  so no measurement is claimed.
- OAK backend with no reachable manager → `NullDepthProvider` (new test).

## 16. Hardware limitations

Not verified, because the hardware is not attached:

- Physical OAK-D operation over a confirmed USB 3.x link.
- Stereo depth accuracy and sustained throughput on the device.
- USB 2.0 vs USB 3.x link negotiation on real hardware.

No physical OAK-D result is claimed anywhere in this report.

## 17. Remaining software limitations

- The installer and portable executable are **unsigned**; SmartScreen will warn.
- The camera bridge on 8766 has no authentication (loopback trust boundary,
  documented in `ipc/bridge.py`).
- `npm run dist` takes about 12 minutes on this machine, mostly 7-Zip
  compression of the portable target.
- No automated test covers the React hooks directly; the packaged smoke test is
  the integration guard for them.

## 18. Artifact sizes and hashes

| Artifact | Size (bytes) | SHA-256 |
|---|---|---|
| `frontend/release/development/SINA Setup 0.4.4-dev.1.exe` | 180 628 711 | `9d0f574b940dbd32aa8d17c34734311735d5ee2b0c5d25748622aca829e4bfe6` |
| `frontend/release/development/SINA 0.4.4-dev.1.exe` | 164 374 162 | `e7e3cd1a7f24fe2460706a4b431418050d8ae8f20780186740e0b88510e72b31` |
| `frontend/release/development/SINA Setup 0.4.4-dev.1.exe.blockmap` | 190 379 | `7e551bf92f97b943f4bac0852421d416bf75df7d6e0dd66f9bea0d08433338b5` |

Historical artifacts 0.1.0–0.4.2 were hashed before and after the build:
`sha256sum -c` reports `OK` for all twelve files.

## 19. Final Git status

```
## main...origin/main
 M CHANGELOG.md
 M docs/troubleshooting.md
 M frontend/src/App.tsx
 M frontend/src/components/CameraPermissionBanner.tsx
 M frontend/src/components/CameraStatusIndicator.tsx
 M frontend/src/components/Notch.tsx
 M frontend/src/hooks/useCameraStatus.ts
 M frontend/src/services/cameraDiagnostics.ts
 M frontend/src/types/camera.ts
 M frontend/test/cameraDiagnostics.test.mjs
 M frontend/test/packagedSmoke.mjs
?? .agents/
```

(The first remediation pass was committed as `4b00c54`; this list is the second
pass on top of it. The report file itself is tracked from that commit.)

`git diff --check` is clean. No secrets, credentials or machine-specific paths
are present in the diff. `.agents/tasks/plan.md` and
`.agents/tasks/verification.md` are untouched (2026-11-29). No release binary is
tracked. Nothing was committed, pushed, tagged, signed or published.

## 20. Push-readiness verdict

**READY FOR FINAL PUSH WITH THE DOCUMENTED USB 3.0/OAK-D HARDWARE LIMITATION.**

The intended commit contains the 12 modified files listed above, including this
report. `.agents/` stays untracked. The only outstanding acceptance item is physical OAK-D testing
over USB 3.x.

## 21. Second pass — browser simulator camera state (2026-12-09)

### Reported symptom

A browser screenshot showed `BROWSER SIMULATOR` at the top, `Camera offline`,
a `Camera status unavailable / Camera bridge offline` banner, `Live camera:
UNKNOWN`, and `Last frame … camera SIMULATED` beside synthetic detections.

### Root cause

`useCameraStatus` opened a WebSocket to `127.0.0.1:8766` in every environment.
The browser build has no Electron main process, so it starts no Python engine
and no camera bridge. The hook therefore reported a dead bridge, and the banner
and pill alert treated that as a hardware failure. The engine, the bridge and
the desktop app were healthy; the fault was that the browser mode asked for a
bridge that is intentionally absent there.

### Fix

- `useCameraStatus({ enabled })`; `App.tsx` passes `{ enabled: isElectron }`.
  With `enabled: false` the hook opens no socket, retries nothing, and reports a
  `SIMULATED` state with `environment: 'browser'`.
- `describeLiveCamera` maps browser mode to `SIMULATED` / `Simulator` /
  “Browser simulator — no hardware camera”. Desktop bridge outages stay
  `UNKNOWN` and now name `127.0.0.1:8766`.
- `CameraPermissionBanner` returns nothing in browser mode; `Notch` does not
  raise the pill alert dot there; `CameraStatusIndicator` uses the simulated dot
  for `SIMULATED` and the offline dot only for `UNKNOWN`.
- `packagedSmoke` waits up to 180 s for the portable target, because the portable
  extracts ~164 MB before the app starts.

### Verification

| Mode | Observed |
|---|---|
| Browser (`npm run dev`, Edge headless, CDP) | badge `BROWSER SIMULATOR`; chip `Simulator` (blue dot); `Live camera: SIMULATED`; `Last frame 21:00:04 · camera SIMULATED`; no banner; no pill alert; `synthetic depth coverage 95%`, `depth: SIMULATED` |
| Desktop packaged, USB webcam | chip `Camera · USB`; `Live camera: CONNECTED`; `Last frame … camera CONNECTED`; no banner |
| Desktop, camera stopped | chip `No camera`; `Live camera: DISCONNECTED`; banner `No camera detected … Detected camera index: 0`; last frame `camera STALE` |
| Desktop, camera restarted | chip `Camera · USB`; `Live camera: CONNECTED`; fresh `Last frame 21:02:57 · camera CONNECTED`; banner gone |
| Packaged smoke | PASS on win-unpacked, installed app and portable |

Tests: `test:camera-diagnostics` 12 passed (was 9); typecheck 0; all other
frontend suites unchanged and passing; `pytest` 954 + 16 subtests; `unittest`
391 OK; `compileall` 0; `npm audit` 0; `pip-audit` clean.

No physical OAK-D test was performed or claimed.

## 22. Third pass — CI runtime maintenance and smoke-test identity (2026-12-10)

### Starting state

Branch `main`, HEAD `304a06d4186a5c111dc34cac10dabe3c4e03fea8`
(`fix(camera): separate browser simulation from desktop status`), identical to
`origin/main`. Working tree clean except the pre-existing untracked `.agents/`,
which was not read, moved, staged or changed.

### Changes in this pass

1. **GitHub Actions Node.js 24 runtime.** Run `48464799048` (commit `304a06d`)
   reported three deprecation warnings: `actions/checkout@v4`,
   `actions/setup-python@v5` and `actions/setup-node@v4` still declared
   `node20`, which GitHub Actions runners force onto Node.js 24 since Node 20
   was removed on 2026-09-23. `.github/workflows/ci.yml` now uses the stable
   majors that declare `node24`:

   | Action | Before | After | Node 24 since |
   |---|---|---|---|
   | `actions/checkout` | `v4` | `v7` | `v5` |
   | `actions/setup-python` | `v5` | `v7` | `v6` |
   | `actions/setup-node` | `v4` | `v7` | `v5` |
   | `actions/upload-artifact` | `v4` | `v6` | `v6` |

   Nothing else in the workflow changed: the `push`, `pull_request` and
   `workflow_dispatch` triggers, `permissions: contents: read`, the
   concurrency group, the Python 3.10/3.13 matrix, the pip and npm cache
   inputs, both audit gates (`--omit=dev --audit-level=moderate` and
   `--audit-level=high`), every test command, the compile check and the
   failure-only artifact upload are as before. No gate was relaxed and no step
   is allowed to fail. The workflow file parses as YAML with jobs `python` and
   `frontend` and matrix `3.10`/`3.13`.

2. **Packaged smoke test identity check.** During this pass the win-unpacked
   smoke test failed the packaged-CSP assertion. The cause was in the test, not
   the app: the debugging port was derived only from the test process id
   (`42000 + pid % 10000`), so an older SINA 0.4.2 build already listening on
   that port answered the CDP requests first. The reported user agent was
   `SINANotch/0.4.2 … Electron/34.5.8`, not this build. The test now:

   - picks the first free loopback port instead of assuming its own;
   - reads `/json/version` and refuses to continue when the user agent is not
     `SINANotch/<version from frontend/package.json>`;
   - still fails immediately when the spawned app exits early.

   No assertion was weakened. The app.asar of the same win-unpacked build was
   confirmed to be the current source: `dist/index.html`
   (`014e87de…e5b2`), `dist-electron/main.js` (`b2b6b51d…6e9b`) and
   `dist/assets/index-DZ9cXod5.js` (`88cee4ed…5f6a`) are byte-identical to a
   fresh `npm run build`.

### Verification in this pass

| Check | Result |
|---|---|
| Python 3.13 `pytest` | 954 passed, 16 subtests passed |
| Python 3.13 `unittest discover` | 391 tests OK |
| Python 3.13 `compileall` | exit 0 |
| Python 3.10 `pytest` | 954 passed, 16 subtests passed |
| Python 3.10 `unittest discover` | 391 tests OK |
| Python 3.10 `compileall` | exit 0 |
| `npm run typecheck` | exit 0 |
| `test:geometry` / `security` / `simulator` / `telemetry-state` / `backend-api` | 9 / 5 / 4 / 3 / 3 passed, 0 failed |
| `test:camera-diagnostics` | 12 passed, 0 failed |
| `test:packaging-policy` | 4 passed, 0 failed |
| `npm run build` | exit 0; renderer bundle `88cee4ed…5f6a` |
| `npm audit` / `--omit=dev` / `--audit-level=high` | 0 vulnerabilities each |
| Packaged smoke, `release/development/win-unpacked` | PASS — preload API, CSP enforced, navigation blocked, telemetry port 18922 allowed, engine healthy, telemetry stream, restart, shutdown, user data |
| Packaged smoke, portable `SINA 0.4.4-dev.1.exe` | PASS — same checks on telemetry port 18923 |
| Browser simulator (`vite` 5173, headless Edge, CDP `Network.webSocketCreated`) | only `ws://localhost:5173/?token=…`; no `127.0.0.1:8766` socket; `body.is-web`; camera chip `Simulator`; `SIMULATOR` text present; no camera banner |
| Process cleanup | no `SINA.exe` or engine `python.exe` left; test ports released |

Artifact hashes are unchanged and still match section 18:
installer `9d0f574b…e4bfe6` (180 628 711 B), portable `e7e3cd1a…0e72b31`
(164 374 162 B), blockmap `7e551bf9…338b5`. No rebuild was needed.

### Not run in this pass

The physical-webcam desktop acceptance, the silent NSIS install/uninstall and
the installed-target smoke test were performed in the previous pass at this
same commit and same artifacts; they were not repeated, because no application
source changed in this pass. Physical OAK-D, USB 3.x, stereo depth accuracy,
code signing and a clean-machine install remain untested and are not claimed.
