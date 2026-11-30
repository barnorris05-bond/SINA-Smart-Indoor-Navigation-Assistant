# SINA — Electron HUD Visual Acceptance & Integration Completion Report

Date: 2026-11-30
Scope: the notch HUD integrated in `782431f` ("Add the notch HUD frontend and its loopback
telemetry bridge"), validated as a real Electron desktop app rather than a browser preview.

---

## 1. Repository state

| Item | Value |
| --- | --- |
| Repository | `C:\Users\Norris\Projects\SINA-Smart-Indoor-Navigation-Assistant` |
| Branch | `main` |
| HEAD at start | `0a1c448` — docs: record 0.4.1 Windows acceptance, installer and portable validation |
| `origin/main` | `374399b` (HEAD is 12 commits ahead; nothing was pushed) |
| Integration commit under test | `782431f` present in history |
| Frontend version | `0.4.1` (`frontend/package.json`) |
| Engine under test | bundled `.venv` Python, `--scenario approaching_person --loop --headless`, mock depth |

The working tree was clean except two untracked task notes under `.agents/tasks/` that are not
part of this work and were left untouched.

## 2. How the app was launched and captured

```bash
cd frontend
npm run build                                   # tsc --noEmit + vite build + esbuild main/preload
npx electron --remote-debugging-port=9222 .      # real Electron shell, real BrowserWindow
```

* The window loaded `file:///…/frontend/dist/index.html` — the built renderer, not a stale page,
  a remote URL or a Vite dev server (`[Renderer] electronAPI = object` in the main log).
* The engine supervisor auto-started the Python engine and `/health` returned `{"ok": true}`.
* Screenshots were taken from the running Electron renderer over the DevTools Protocol
  (`Page.captureScreenshot`), and driven through its real DOM and IPC bridge
  (`window.electronAPI.engine.*`), i.e. the screenshots are of the actual Electron app.
* The `BrowserWindow` is transparent, so a screenshot carries alpha and looks washed out on a
  white matte. For legibility a fixed dark gradient `div` was injected *behind* the HUD content
  only while a frame was captured, and removed afterwards. No HUD pixel, size or colour was
  altered, and no desktop wallpaper or other window was captured.
* Every numeric claim below comes from `docs/evidence/electron-hud/acceptance-log.json`, written
  by the acceptance driver from live DOM reads and engine frames.

## 3. Defects found and fixed

All five were discovered by running the app, not by reading it.

### 3.1 The HUD could never attach to the engine (critical)

`frontend/src/hooks/useBackendTelemetry.ts` and `frontend/src/services/backendApi.ts` passed
`targetAddressSpace: 'loopback'`. Chromium validates that field against `IPAddressSpace`, where
`'loopback'` is not a member:

```
Failed to execute 'fetch' on 'Window': Failed to read the 'targetAddressSpace' property from
'RequestInit': The provided value 'loopback' is not a valid enum value of type IPAddressSpace.
```

The fetch threw synchronously, so **no request ever left the renderer** and the network panel
showed nothing at all. With a healthy engine on `127.0.0.1:8765` the HUD sat in
`Link: Standalone demo`. The hint was removed from both call sites.

### 3.2 A crashed engine was never restarted (critical)

`EngineSupervisor.handleUnexpectedExit` set the state to `starting` and then called `start()`
two seconds later — but `start()` treats `starting` as "a launch is already in flight" and
returns immediately. The retry could never run: after the first crash the supervisor stayed in a
fake `starting` state forever while the engine was dead. Retries now run from `stopped`, and a
recovered engine clears the stale `lastError`.

### 3.3 Overlapping SSE retry chains raced the demo fallback (major)

Each `onBridgeConfigChange` event started another `connectFetchStream` loop, and aborting one
loop still scheduled its own retry from `finally`. Several chains ran at once, so the
"15 failed attempts → simulator" threshold was reached in seconds even while the bridge was
reachable. A generation counter now guarantees a single stream loop; superseded attempts neither
count nor reschedule.

### 3.4 The expanded window swallowed desktop clicks (medium)

`App.tsx` asked for fixed `660` / `820` px window heights while the panel rendered ~620 px, so an
invisible 40 px strip below the HUD still received mouse events while expanded (click-through is
only active when collapsed). The window height is now measured from the rendered panel
(`ResizeObserver` + a settle pass after the expand transition). Measured dead strip: **40 px → 1 px**
(collapsed: 2 px).

### 3.5 HUD polish (minor)

* Diagnostics showed a negative frame age (`Frame: 1627 (-231 ms ago)`) because a frame can arrive
  after the 500 ms clock tick; the value is now clamped at zero.
* Obstacle distance wrapped to two lines (`2.42 m` / `(SIM)`); the column is wider and the cell
  no longer wraps.

## 4. Verified behaviour (after the fixes)

Every row was read from the running app; `waited` is the transition latency measured by the
driver.

| # | State | Evidence | Result |
| --- | --- | --- | --- |
| 10 | Live, expanded | `10-expanded-live.png` — `SIMULATED`, `depth coverage 100%`, `15 fps`, `det: truth`, person 2.42 m | PASS |
| 11 | Diagnostics | `11-expanded-diagnostics.png` — `Link: Live (SINA bridge)`, `Engine: healthy (PID 2164)`, `Frame: 21957 (0 ms ago)` | PASS |
| 12 | Audio muted | `12-expanded-muted.png` — control label `Muted`, engine frame `audio_muted: true` (seq 24363) | PASS |
| 13 | Scenario switch | `13-scenario-switch.png` — chip *Crossing Chair*, engine frame `scenario: crossing_chair`, decision `MOVE_LEFT` | PASS |
| 14 | Backend disconnect | `14-disconnected-stale.png` — `STALE` badge, decision withdrawn to `Waiting`, in **1.6 s**; frame read fails | PASS |
| 15 | Reconnect | `15-recovered-live.png` — supervisor restarted the engine (new PID 32892, `lastError: null`), live again **0.8 s** after the stale observation | PASS |
| 16 | Emergency STOP | `16-emergency-stop.png` — `Stop`, "Imminent collision: person (track #1) (TTC 1.2s)", CENTER 1.1 m, red shell tint | PASS |
| 17 | Collapsed pill | `17-collapsed-pill.png` — 240×52, `Continue`, live dot | PASS |
| 18 | Demo fallback | `18-demo-fallback.png` — `Link: Standalone demo`, `Engine: stopped`, "Simulated telemetry…" note; reached after 15 failed attempts (56 s) | PASS |
| 19 | Demo → live | `19-restored-live.png` — drawer flips to `Live (SINA bridge)`, `healthy (PID 31824)` | PASS |

Additional measurements:

* **Scenario switch and mute really reach the engine.** After clicking the chip the *engine's*
  own frame reported `crossing_chair`, and after clicking mute it reported `audio_muted: true` —
  both changes are visible in the pipeline, not just in React state.
* **Demo is never mistaken for live.** In demo the drawer says `Standalone demo`, the scenario
  heading drops "(sent to backend)", and the footer reads "Simulated telemetry. Start SINA with
  --telemetry-port 8765 for live data."
* **A live link is never downgraded to the simulator.** Killing the engine produced `STALE` with
  the decision withdrawn, never simulator frames; frames keep their last values and are labelled.
* **`seq` restarts with a restarted engine** (406, 455, 14769 …) and the HUD tolerates it — the
  UI only requires frame *freshness*, not a monotonic counter across processes.

## 5. Window behaviour and visual findings

Native window styles read with `GetWindowLong` while the app was running:

| State | Size | `exStyle` | Topmost | Input-transparent |
| --- | --- | --- | --- | --- |
| Collapsed idle | 240×52 | `0x80028` | yes | yes (`WS_EX_TRANSPARENT` while collapsed; `clickThroughOnIdle` default) |
| Expanded | 440×650 | `0x00008` | yes | no (interactive, as intended) |

* Frameless, transparent, always-on-top; the HUD expands downward from the pill anchor and
  returns to it, so the user's chosen position survives expand/collapse.
* Transparency verified from the capture's alpha: the rounded shell is opaque, the window corners
  and the area beside the pill are fully transparent.
* Visual pass at 440×635–875 CSS px (125 % Windows scaling): no clipped text, no overlap, no
  horizontal/vertical scroll (`overflow: [0, 0]` in every step), no off-screen controls, and the
  diagnostics drawer grows the window to its measured height (842–859 px).
* Identity preserved: dark liquid-glass shell, single specular edge, terracotta/cream accents,
  one decision pill, three region lanes, compact typography. Nothing was restyled beyond the two
  layout defects in §3.5.
* Keyboard: `Esc` collapses *unless* the current decision is `STOP`, where the safety
  auto-expand immediately re-opens the HUD. This is intentional (a hazard must stay visible) but
  it means Esc cannot hide the HUD during a stop; documented rather than changed.

## 6. Security review

| Check | Result |
| --- | --- |
| `contextIsolation` / `nodeIntegration` | `true` / `false` — renderer cannot touch Node |
| Preload surface | closed allowlist of IPC calls, no raw `ipcRenderer` exposure |
| IPC config writes | `sanitizeConfigPatch` accepts only known keys with validated types/enums |
| `notch:open-url` | only `http:`/`https:` reach `shell.openExternal` |
| Bridge authentication | `curl http://127.0.0.1:8765/telemetry` without a token → `401 unauthorized: invalid or missing bearer token` |
| Token handling | generated per app run, passed to the engine as `--telemetry-token`/env and to the renderer over IPC; never logged or persisted |
| Navigation | renderer loads only the packaged local `dist/index.html`; no external URL loading |
| Residual risk | `sandbox: false` is still set on the window; telemetry/control endpoints are plain HTTP on loopback (any local process that learns the token can post controls) |

No new vulnerability was introduced by the fixes; the `targetAddressSpace` removal has no security
effect because the request was already refused by the browser.

## 7. Test and build results

| Check | Command | Result |
| --- | --- | --- |
| Python tests | `./.venv/Scripts/python.exe -m pytest -q` | **774 passed, 16 subtests passed** (26 s) |
| unittest | `python -m unittest discover -s tests -t .` | `OK` |
| Byte-compile | `python -m compileall . -x "\.venv\|release\|node_modules" -q` | exit 0 |
| TypeScript | `cd frontend && npm run typecheck` | exit 0 |
| Renderer + Electron bundles | `npm run build` | exit 0 (`vite build`, `esbuild main.ts`, `esbuild preload.ts`) |
| Window geometry | `npm run test:geometry` | 9 pass / 0 fail |

Baseline for comparison: the report of `782431f` recorded **738 passed, 16 subtests**. The current
count (774) is the sum of tests added by the intervening commits, not by this task; this task added
no Python tests and removed or weakened none. The only automated frontend coverage is the geometry
suite (9 tests) — the renderer and supervisor have no unit tests, which is why the defects above
were only caught by running the app.

## 8. Not verified (explicitly)

* **Clean-machine installation was not tested.** The `0.4.2` artifacts were built and a real
  install/launch/uninstall round-trip was performed on this machine (section 11), but not on a
  fresh Windows profile without Python, Node or the repo checkout.
* **Click-through was verified at the Win32 style level, not by clicking the desktop.** The window
  carries `WS_EX_TRANSPARENT` while collapsed, but no synthetic desktop click was injected into the
  user's session to prove it lands on the window underneath.
* **Live camera / OAK-D paths were not exercised** (no USB 3.0 device, and the `webcam` input source
  was switched back to the documented `synthetic` default before acceptance; see §9).
* Audio output itself (TTS audibility, spatial panning) was not listened to; only the mute control
  and its propagation to the engine were verified.
* Multi-monitor placement, other Windows scaling factors, and the HUD composited over a real
  desktop wallpaper were not exercised (captures use an injected neutral backdrop).
* The packaged app's `app.asar` engine resolution (`resources/engine`) was not re-tested; acceptance
  ran the repo checkout with the bundled `.venv`.

## 9. State left on the machine

* The app used for acceptance was started from `frontend` with `npx electron .`; it auto-starts the
  Python engine on port 8765. Both were shut down after the run.
* `%LOCALAPPDATA%\SINA-Notch\sina-config.json` had been left with `"inputSource": "webcam"` from an
  earlier session, which made the engine open the real camera and publish `__external__` frames.
  It was set back to the documented default `"synthetic"` (scenario `approaching_person`) for
  acceptance, and left there.
* QA scripts (CDP driver, acceptance driver, window-style probe) live in
  `%TEMP%\sina-hud-qa\`, outside the repository. Nothing temporary was added to the app assets.

## 10. Final acceptance classification

**PASS — DESKTOP HUD ACCEPTANCE (development build).**

Electron rendering, window sizing/placement, click-through styling, always-on-top behaviour,
typography and layout, live telemetry with real engine frames, mute, scenario switching,
emergency STOP, disconnect (`STALE`), automatic engine restart and reconnect, labelled demo
fallback and the demo→live transition were all exercised in the real Electron app, and four of the
five defects found were blocking. The frontend is no longer a build-only artefact.

Superseded by section 11: a `0.4.2` installer and portable exe were built from this commit and
passed a real install -> launch -> live-telemetry -> close -> uninstall round-trip.

Not claimed: **RELEASE VERIFIED** in the sense of production readiness or a clean-machine test -
there is no code signature, and only this machine was exercised.

## 11. Release candidate artifacts and installation smoke test (0.4.2)

`frontend/package.json` was bumped `0.4.1` -> `0.4.2` (the 0.4.1 artifacts were left untouched) and
`npm run dist` rebuilt the bundled runtime, renderer, Electron bundles and Windows targets from this
commit with exit status 0 and no build errors.

| Artifact | Size (bytes) | Size (MB) |
| --- | --- | --- |
| `frontend/release/SINA Setup 0.4.2.exe` (NSIS x64) | 166,527,021 | 158.8 |
| `frontend/release/SINA 0.4.2.exe` (portable) | 150,895,525 | 143.9 |
| `frontend/release/win-unpacked/` (unpacked) | — | — |

Packaged-content checks: `resources/app.asar` carries `package.json` version `0.4.2` and the
renderer bundle `dist/assets/index-*.js`; `resources/engine/app/telemetry.py` and
`telemetry_bridge.py` ship inside the engine tree, and `resources/python/python.exe` is present so
no system Python is required. The built renderer no longer contains any `targetAddressSpace` usage.

Packaged runtime (`release/win-unpacked/SINA.exe`, evidence `20-packaged-live.png`): the window
loaded from `app.asar`, the supervisor started the bundled engine (`/health` -> `{"ok":true}`) and
the HUD reported `Link: Live (SINA bridge)`, `Engine: healthy (PID 37112)`,
`Frame: 101318 (0 ms ago)` in a measured 860 px window over an 859 px panel. The 0.4.1 failure mode
(a healthy engine shown as "Standalone demo") is gone in the packaged build.

Installation smoke test, genuinely executed:

1. `SINA Setup 0.4.2.exe /S` -> exit 0; installed to `%LOCALAPPDATA%\Programs\SINA`
   (`SINA.exe`, `Uninstall SINA.exe`, Chromium resources present).
2. Launched the installed `SINA.exe` -> window loaded
   `%LOCALAPPDATA%\Programs\SINA\resources\app.asar\dist\index.html`, engine healthy
   (`PID 41492`), HUD `Link: Live (SINA bridge)`, `Frame: 40368 (0 ms ago)`, decision `Slow down`,
   860/859 px.
3. Quit through the HUD's own IPC (`closeApp`) -> app and engine exited, no `python` process left.
4. `Uninstall SINA.exe /S` -> exit 0; install directory removed; no processes left.

Not exercised: desktop/start-menu shortcut behaviour, per-machine install, upgrade-in-place over
0.4.1, and installation on a machine without this repository. No code-signing certificate is
configured, so Windows SmartScreen will warn on first run.
