# SINA 0.4.4 — Final Release Acceptance Report

Date: 2026-12-05
Repository: `C:\Users\Norris\Projects\SINA-Smart-Indoor-Navigation-Assistant`
(`https://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant`)

Verdict: **PASS WITH HARDWARE LIMITATIONS**

---

## 1. Starting commit and branch

| Item | Value |
|---|---|
| Branch | `main` |
| Starting commit | `615799a3baa4c0a52937313ccb773d2012ba32a5` |
| `origin/main` at start | `615799a3baa4c0a52937313ccb773d2012ba32a5` (identical) |
| `git status --short --branch` at start | `## main...origin/main`, only `?? .agents/` |
| HEAD at end | `615799a3baa4c0a52937313ccb773d2012ba32a5` (unchanged) |

Both worktrees listed by `git worktree list` other than `main` were left untouched. No
commit, push, merge, tag, branch, release, signing, upload or deploy was performed.

## 2. Final local Git status

```
## main...origin/main
 M frontend/package-lock.json
 M frontend/package.json
 M frontend/src/components/CameraStatusIndicator.tsx
 M frontend/src/components/ExpandedPanel.tsx
 M frontend/src/hooks/useCameraStatus.ts
 M frontend/test/packagingPolicy.test.mjs
?? .agents/
?? frontend/src/services/cameraDiagnostics.ts
?? frontend/test/cameraDiagnostics.test.mjs
```

`.agents/tasks/plan.md` (27 533 B) and `.agents/tasks/verification.md` (3 362 B) are the
pre-existing untracked files, still dated 2026-11-29 and unmodified.

## 3. Changes implemented

1. **Live camera-state defect fixed.** The expanded diagnostics panel no longer uses the
   telemetry frame's `camera_status` as current device state.
2. **Single authoritative selector.** `frontend/src/services/cameraDiagnostics.ts` owns the
   live-state derivation, the staleness constant and the historical frame label.
3. **Shared staleness policy.** `CAMERA_STATUS_STALE_AFTER_MS` (4 000 ms) is exported from
   that module and consumed by `useCameraStatus`, so both surfaces apply one rule.
4. **Packaging exclusions.** `extraResources` for `engine` and `python` now exclude
   `__pycache__/`, `*.pyc`, `*.pyo`.
5. **Acceptance build version** raised to `0.4.4-dev.1` in `package.json` and
   `package-lock.json` (build output stays in `release/development`, never `release/0.4.3`).

Distribution version was bumped because the acceptance build must be identifiable; the
`packagingPolicy` test that asserts the development version was updated with it.

## 4. Files modified

| File | Change |
|---|---|
| `frontend/src/services/cameraDiagnostics.ts` | **new** — `describeLiveCamera`, `describeLastFrameCamera`, `CAMERA_STATUS_STALE_AFTER_MS` |
| `frontend/test/cameraDiagnostics.test.mjs` | **new** — 9 regression tests |
| `frontend/src/components/ExpandedPanel.tsx` | live line from IPC state; historical frame line labelled |
| `frontend/src/components/CameraStatusIndicator.tsx` | chip derives from the same selector |
| `frontend/src/hooks/useCameraStatus.ts` | imports the shared staleness constant |
| `frontend/test/packagingPolicy.test.mjs` | version assertion + cache-exclusion assertions |
| `frontend/package.json` | version `0.4.4-dev.1`, `test:camera-diagnostics`, resource exclusions |
| `frontend/package-lock.json` | version `0.4.4-dev.1` |
| `CHANGELOG.md`, this report | documentation of the verified change |

## 5. Live camera-state defect and fix

Data path traced: `camera/subsystem.py` + `camera/camera_manager.py` → `ipc/bridge.py`
(`/status`, `/ws/status` on 127.0.0.1:8766) → `useCameraStatus` → `CameraStatusIndicator`
(chip) and `ExpandedPanel` (diagnostics).

The chip was already correct; the diagnostics line printed `frame.camera_status`, which is
frozen at capture time. The fix routes both surfaces through `describeLiveCamera`, which
returns `CONNECTED | DISCONNECTED | ERROR | SIMULATED | UNKNOWN`; `UNKNOWN` is used whenever
`bridgeOnline` is false (socket closed or no message for 4 s). The frame's state is rendered
separately as `Last frame 20:42:49 · camera STALE`, marked in its tooltip as capture-time
state.

Observed in the packaged application (CDP text dump of the real renderer):

* connected — chip `Camera · USB 26 fps`, panel `Live camera: CONNECTED` / `Last frame 20:42:49 · camera CONNECTED`
* stopped — chip `No camera`, panel `Live camera: DISCONNECTED` / `Last frame 20:42:49 · camera STALE`
* restarted — chip `Camera · USB 28 fps`, panel `Live camera: CONNECTED` / `Last frame 20:42:58 · camera CONNECTED`
* before the first status arrived — panel `Live camera: UNKNOWN` (no invented state)

## 6. Regression tests added

`frontend/test/cameraDiagnostics.test.mjs` (`npm run test:camera-diagnostics`, 9 tests, 9 passed):

1. connected camera → `CONNECTED` with backend/fps detail
2. intentional stop → `DISCONNECTED`, `No camera`
3. stale bridge (aged-out `CONNECTED` payload) → `UNKNOWN`, `live === false`
4. no status at all → `UNKNOWN`, never an invented camera state
5. `ERROR` and `SIMULATED` keep their own tokens
6. last-frame telemetry stays historical and does not override live state
7. restart restores `CONNECTED` only from a fresh status
8. chip and expanded panel both call `describeLiveCamera`; neither reads `frame.camera_status`
9. staleness constant is 4 000 ms, imported by `useCameraStatus`, no local literal

No existing staleness protection or IPC validation was weakened.

## 7. Packaging exclusions

Before: `frontend/release/development/win-unpacked/resources/engine` contained 233
`__pycache__`/`.pyc` entries.

After rebuild:

```
find .../resources/engine \( -name __pycache__ -o -name '*.pyc' -o -name '*.pyo' \) | wc -l   → 0
find .../resources/python \( -name __pycache__ -o -name '*.pyc' -o -name '*.pyo' \) | wc -l   → 0
```

Required runtime files verified present: `main.py`, `requirements.txt`,
`camera/camera_manager.py`, `camera/rgb.py`, `camera/depth.py`, `ipc/bridge.py`,
`app/runner.py`, `app/telemetry_bridge.py`. Portable artifact dropped from 168 606 339 B
(`dev.0`) to 164 368 307 B (`dev.1`), consistent with the removed caches.

## 8. Portable build verification

`npm run dist` → exit 0 (no code signing certificate configured, signing skipped).

| Artifact | Bytes | SHA256 |
|---|---|---|
| `release/development/SINA 0.4.4-dev.1.exe` | 164 368 307 | `2abe1ab63f213acc915e099dfd60576c1bf1570ddff7d0f6fa3ba131752e6cdb` |
| `release/development/SINA Setup 0.4.4-dev.1.exe` | 180 628 251 | `ad4b974ae46680b8dc6e6433ad51693943d4d200d921097270d7bdbdb9776658` |
| `release/development/SINA Setup 0.4.4-dev.1.exe.blockmap` | 190 353 | `cdac5915c8c16dc522fad7d8f635c99cfb7576201451b600f45ed7ee48e9d698` |

Portable launch: bridge reachable after 32 s (self-extraction), HUD rendered the liquid-glass
panel with no white screen, engine child started, and `Live camera: UNKNOWN` before any
status arrived. Graceful quit left no `SINA`/`python` processes and no listeners on
8765/8766.

`win-unpacked` is 565 MB; bundled runtime `resources/python` reports Python 3.13.9 while the
host `python` is 3.14.7, confirming isolation from the machine installation.

## 9. NSIS installation and uninstallation

No prior SINA installation existed (`%LOCALAPPDATA%\Programs\SINA`, `%Program Files\SINA` and
the HKCU/HKLM uninstall keys were all absent), so nothing could be overwritten.

Installed with `SINA Setup 0.4.4-dev.1.exe /S /D=C:\Users\Norris\AppData\Local\Temp\sina-nsis-test\SINA-install`
(exit 0), 566 MB. Installed tree contained `SINA.exe`, `app.asar`, `resources/engine`
(`main.py`, `camera/camera_manager.py`, `ipc/bridge.py`, `app/runner.py` present),
`resources/python/python.exe` (3.13.9), zero bytecode/cache entries, the Start Menu shortcut
`SINA.lnk`, the `Uninstall SINA.exe` uninstaller, and the uninstall registry entry
`SINA 0.4.4-dev.1`.

Installed runtime: the engine child was
`...\SINA-install\resources\python\python.exe ...\SINA-install\resources\engine\main.py
--telemetry-port 8765 --telemetry-token … --parent-pid … --headless --ipc-port 8766`, i.e.
the bundled runtime from the installed location, not the development environment. Synthetic
mode reported `camera_provenance SIMULATED` / `depth_provenance SIMULATED` and the new
`Live camera:` / `Last frame …` lines. Graceful quit left no orphan processes and released
8765/8766.

Uninstall (`Uninstall SINA.exe /S`, exit 0) removed the installation directory immediately,
removed the Start Menu shortcut and the uninstall registry entry. `%LOCALAPPDATA%\SINA-Notch`
was retained (config intact, `inputSource: synthetic`), matching the installer's
keep-user-data behaviour. `%LOCALAPPDATA%\Programs` and the repository were untouched.

## 10. Bundled runtime verification

| Check | Result |
|---|---|
| Packaged interpreter | `resources/python/python.exe` → Python 3.13.9 |
| Host interpreter | `python -V` → Python 3.14.7 |
| Engine launched from installed/portable tree | observed in `Win32_Process` command lines |
| Runtime imports | engine started and served `/status` without the dev venv |
| External dependency | none beyond OS + user data (`%LOCALAPPDATA%\SINA-Notch`) |

## 11. Camera start / stop / restart (packaged app, USB webcam index 0)

| Step | Evidence |
|---|---|
| start | `{"success": true, "status": "CONNECTED"}`, `backend usb`, `CAP_MSMF`, 640×360, 30 fps negotiated, `fps_capture 24.57`, `last_frame_age_s 0.042`, `available_devices [0]` |
| HUD connected | chip `Camera · USB 26 fps`; panel `Live camera: CONNECTED` |
| stop | `{"success": true, "status": "DISCONNECTED"}`, `fps_capture null`, `last_frame_age_s null`; chip `No camera`; panel `Live camera: DISCONNECTED` + `Last frame … camera STALE` |
| no new frames after stop | `last_frame_at` cleared, telemetry went STALE and withdrew obstacles/decision |
| app survived stop | Electron and engine processes still running, bridge still serving `/status` |
| restart | `{"success": true, "status": "CONNECTED"}`, `fps_capture 27.62`, `last_frame_age_s 0.017`; chip `Camera · USB 28 fps`; panel `Live camera: CONNECTED` |
| shutdown | no `SINA`/`python` processes, no listeners on 8765/8766/933x |

Honesty check: with `inputSource: synthetic`, `/camera/start` and `/camera/select` are refused
with `{"success": false, "error": "this run has no live camera (synthetic source)"}` — the
engine never substitutes a camera behind the user's back. Config was restored to `synthetic`
afterwards from a backup taken before the test.

## 12. Python test results by interpreter

Both environments were throwaway `uv` venvs with `requirements-dev.txt` (no DepthAI), run from
the repository root.

| Check | Python 3.10.21 | Python 3.13.15 |
|---|---|---|
| `pytest -q` | 953 passed, 16 subtests (52.15 s) | 953 passed, 16 subtests (47.31 s) |
| `unittest discover -s tests -t .` | 391 tests, OK | 391 tests, OK |
| `compileall camera ipc app main.py` | exit 0 | exit 0 |
| camera/webcam/OAK subset | 169 passed | 169 passed |
| `depthai` installed | no | no |

DepthAI-absent behaviour (`camera.camera_manager.dai is None`): `CameraManager().start()`
raises `RuntimeError: DepthAI is not installed, so the OAK-D backend is unavailable…`, status
remains `DISCONNECTED`, and `camera.rgb`/`camera.depth` import without DepthAI.

DepthAI-present path (separate 3.13 venv with `requirements-oak.txt`, depthai 3.7.1):
`tests/integration/test_oak_compatibility.py` + `tests/test_oak_provider.py` → 41 passed.

## 13. Frontend / Electron results

| Suite | Result |
|---|---|
| `tsc --noEmit` (typecheck) | exit 0 |
| geometry | 9 passed |
| security policy | 5 passed |
| simulator | 4 passed |
| telemetry state | 3 passed |
| backend API | 3 passed |
| camera diagnostics (new) | 9 passed |
| packaging policy | 4 passed |
| production build (`vite` + `esbuild`) | exit 0, `dist/assets/index-*.js` 286.18 kB (89.38 kB gzip) |

Electron main-process behaviour was exercised through the real packaged runtimes
(window sizing/wake overlay, engine supervision, preload IPC, HUD) rather than a separate
unit suite; no main-process unit suite exists in this repository.

## 14. Security audit

| Check | Result |
|---|---|
| `npm audit --omit=dev` | 0 vulnerabilities |
| `npm audit` | 10 moderate, **development-only** (glob ≤14.0.5 via `electron-builder` → `app-builder-lib` → `@electron/asar`); the only offered fix is a breaking downgrade to `electron-builder@25.1.8`, so it was not applied |
| `pip-audit -r requirements.txt` | no known vulnerabilities |
| `git diff --check` | clean |
| Secret scan of the diff | no hits (only the identifier `live.token` in a comparison) |
| IPC bridge | binds 127.0.0.1 only, rejects non-loopback `Host` and foreign `Origin` |
| Telemetry bridge | bearer-token authenticated; `/telemetry` returns 401 without it |
| Camera selection | explicit `device_index`, validated 0–9; no silent substitution |

## 15. Historical artifact integrity

Baseline of 3 162 files (`release/` top level + `release/win-unpacked` tree) hashed before the
rebuild, re-hashed afterwards: `diff` reports **0 changed lines**. Spot checks:

```
ec6111206e9ad8daae6a78f8ef2736482e805a6f15e924007af3ed99d3185ade *frontend/release/SINA 0.4.2.exe
7866a96f9cc6fa98041ba58cf01284bfb4cea06748ccc6927f9ea88d238a1b89 *frontend/release/SINA Setup 0.4.2.exe
c9576b187d75466585795e1d7c38b3b921b7572233f08a9bdfac6ec24ca9faff *frontend/release/win-unpacked/SINA.exe
```

All 0.1.0–0.4.2 installers, portables, blockmaps, `builder-debug.yml` and the preserved
`win-unpacked` tree are unchanged. `frontend/release/0.4.3/` does not exist in this checkout
(git tracks no files under `frontend/release`, which is gitignored). New output was confined
to `release/development`, from which only this build's `*.nsis.7z` intermediates were removed.

## 16. Newly generated artifact hashes

See section 8. Development build only; nothing was published or uploaded.

## 17. Known limitations

* `npm audit` shows 10 moderate advisories in build tooling only; fixing them requires a
  breaking `electron-builder` downgrade and was intentionally not done.
* The development installer and portable executable are **unsigned**.
* The installer was acceptance-tested as a per-user install into an isolated temp directory;
  a per-machine (`Program Files`) install was not exercised.
* No OAK-D hardware was attached: OAK-D support is verified only at the software level.
* Only camera index 0 was available; no multi-camera enumeration test was performed.
* With a synthetic source the HUD legitimately shows `Live camera: UNKNOWN` until the first
  camera status message arrives, including the "engine is not reporting camera status" banner.

## 18. Hardware / environment tests not performed

* Physical OAK-D camera and stereo depth measurement — **unverified**; nothing in this change
  claims measured OAK-D depth.
* OS-level camera permission denial was not induced in this run; the behaviour remains covered
  by automated tests (`tests/unit/test_windows_permissions.py`) and by an earlier physical test.
* Multi-camera selection and hot-unplug of a physical device were not performed.
* Code signing, notarisation, publishing and update-channel testing were not performed.

## 19. Final verdict

**PASS WITH HARDWARE LIMITATIONS**

The live camera-state defect is fixed and demonstrated in the packaged, installed and portable
builds; packaging is free of cache/bytecode debris; the bundled Python runtime is confirmed in
use; the NSIS installer was actually installed, exercised and cleanly uninstalled; Python
(3.10, 3.13) and frontend/Electron suites pass; no new dependency vulnerabilities were
introduced; and every historical release artifact is byte-identical. OAK-D physical depth,
multi-camera, permission-denial induction and code signing remain unverified and are not
claimed.
