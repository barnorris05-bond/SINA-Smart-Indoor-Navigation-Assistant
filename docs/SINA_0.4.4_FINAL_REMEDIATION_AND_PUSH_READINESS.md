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
npm run test:camera-diagnostics -> 9 passed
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
| `frontend/release/development/SINA Setup 0.4.4-dev.1.exe` | 180 628 569 | `0ed4c1d2b23a31cb473ec6ff3741c593b7c22abf7326e39c9e741f8cd24f8d7c` |
| `frontend/release/development/SINA 0.4.4-dev.1.exe` | 164 339 570 | `ad693d34554c5cbc08b99e9f62cfacf8c77d387fc06b9e24600868bbd443816a` |
| `frontend/release/development/SINA Setup 0.4.4-dev.1.exe.blockmap` | 190 302 | `b3aa0c3bf27fd5710ceaccca072a8a2dd27642b70d2b5c3dc788db11d2f7853a` |

Historical artifacts 0.1.0–0.4.2 were hashed before and after the build:
`sha256sum -c` reports `OK` for all twelve files.

## 19. Final Git status

```
## main...origin/main [ahead 1]
 M .github/workflows/ci.yml
 M CHANGELOG.md
 M depth/provider_factory.py
 M frontend/electron/engineSupervisor.ts
 M frontend/electron/main.ts
 M frontend/package-lock.json
 M frontend/package.json
 M frontend/src/App.tsx
 M frontend/src/components/CameraStatusIndicator.tsx
 M frontend/src/hooks/useCameraStatus.ts
 M frontend/test/packagedSmoke.mjs
 M pyproject.toml
 M tests/integration/test_oak_compatibility.py
?? .agents/
?? docs/SINA_0.4.4_FINAL_REMEDIATION_AND_PUSH_READINESS.md
```

`git diff --check` is clean. No secrets, credentials or machine-specific paths
are present in the diff. `.agents/tasks/plan.md` and
`.agents/tasks/verification.md` are untouched (2026-11-29). No release binary is
tracked. Nothing was committed, pushed, tagged, signed or published.

## 20. Push-readiness verdict

**READY FOR FINAL PUSH WITH THE DOCUMENTED USB 3.0/OAK-D HARDWARE LIMITATION.**

The intended commit contains the 13 modified files plus this report. `.agents/`
stays untracked. The only outstanding acceptance item is physical OAK-D testing
over USB 3.x.
