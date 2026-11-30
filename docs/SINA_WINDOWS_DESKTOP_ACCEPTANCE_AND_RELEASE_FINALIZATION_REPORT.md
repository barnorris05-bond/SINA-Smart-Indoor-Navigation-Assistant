# SINA — Windows Desktop Acceptance & Release Finalization Report

**Date:** 2026-11-30
**Repository:** `C:\Users\Norris\Projects\SINA-Smart-Indoor-Navigation-Assistant` (the stale Python-only clone at `C:\Users\Norris\SINA-…` was not touched)
**Branch:** `main`, local commits only — nothing pushed, deployed or published
**Version:** 0.4.0 → **0.4.1**

Evidence labels: **Verified** (executed, output recorded), **Simulated** (unit-level with synthetic display geometry), **Not tested**, **Hardware dependent**, **Inconclusive**.

---

## 1. Initial state

| Item | Value |
|---|---|
| HEAD | `4b9ccbc` (`docs: record bundled runtime…`) |
| Ahead of origin | 10 commits |
| Working tree | clean except untracked `.agents/` (left alone) |
| Version | 0.4.0 |
| Artifacts | `SINA Setup 0.4.0.exe` 166,524,850 B; `SINA 0.4.0.exe` 150,907,190 B; 0.1.0–0.3.0 preserved |
| Runtime | `.runtime/python` present, packaged as `resources/python` |
| Model | `models/yolov8n.onnx` 12,805,802 B |

All earlier artifacts and the model were preserved; no reset/clean/checkout was used.

## 2. Issues discovered

1. **Idle click-through was never applied.** `clickThroughOnIdle` existed in the schema and was read by nothing. Electron main had no notion of it, so the idle pill always intercepted mice.
2. **Window position was never restored.** `savedWindowPos` was written nowhere and read nowhere; the HUD was re-centred on the primary display at every launch and on every `display-metrics-changed`.
3. **Restoring from the wake overlay used the fullscreen bounds.** `notch:exit-wake-overlay` called `resolveRestoreBounds(bounds.width, bounds.height)` *after* the window had been resized to the whole display, so the clamp pushed the anchor to the screen origin (observed rect `648,0` instead of the saved `300,200`).
4. **Expanding the panel moved the HUD permanently.** The panel is 660 px tall; clamping it into a 960 px work area with `y=420` shifted it to `y=300`, and that transient position was then persisted. Verified by config inspection: saved position changed `420 → 300` after one expand.
5. **8 px horizontal drift after restore.** Native pill was created 224 wide, the renderer immediately resized it to 240, re-centring on the old centre.
6. **Startup stole focus.** The window was created visible and shown with default activation.
7. **A renderer crash left an invisible application** still owning the engine and camera.
8. **Context selection / wake overlay only covered the primary display**, and `display-removed` was not handled at all.
9. **IPC accepted arbitrary payloads** (`notch:resize` sizes, `config:set` objects).
10. **Graceful shutdown confusion during testing**: `taskkill /PID` (no `/F`) targets whichever process matched first; Electron spawns several `SINA.exe` processes. This is a test-methodology hazard, not a product defect — the product was re-tested with `WM_CLOSE` on the main window (what Alt+F4 sends).

## 3. Root causes

- Click-through and placement logic lived **only in the renderer**, which cannot set native window flags and has no access to the persisted config before its first effect runs.
- Overlay transitions reused the *current* (overlay-sized) bounds as the restore input instead of a saved snapshot.
- Anchor was implicitly "whatever the window bounds are now", so any transient resize became the new anchor.
- No `showInactive()` / `show:false`, so Electron's default activation applied.
- No `render-process-gone` handler.

## 4. Fixes implemented

`frontend/electron/main.ts`
- Main owns click-through state (`applyClickThrough`), applied **before** the window is shown from `config.clickThroughOnIdle`, re-applied after wake/context overlays and on config changes.
- `show: false` + `showInactive()` on `ready-to-show`; second-instance activation also uses `showInactive()`.
- Stable anchor (`anchorCenterX`, `anchorTop`) updated only while collapsed; expand/collapse always grow from it.
- `boundsBeforeOverlay` snapshot restored exactly after wake and context selection.
- Position persisted (debounced 400 ms) only when the window is the collapsed pill; `recenter` clears it.
- Placement clamped with `clampToDisplays` on create, resize, restore and on `display-added` / `display-removed` / `display-metrics-changed`.
- Context selection covers the union of all displays (negative coordinates supported).
- `render-process-gone` → log + `app.quit()` so the engine stop path runs.
- `notch:resize` clamps sizes (120–1200 × 40–900) and validates types; `notch:set-ignore-mouse-events` requires a boolean.
- `config:set` sanitizes patches; `alwaysOnTop` changes apply immediately.
- Native pill constants match the renderer (240×52).

`frontend/electron/configManager.ts`
- `sanitizeConfigPatch()` — whitelisted keys and types, bounded port/indices/scenario/provider, finite `savedWindowPos`; used both on load and on IPC writes.

`frontend/electron/windowGeometry.ts` (new)
- Pure geometry: `unionBounds`, `clampToDisplays`, `centerTopPosition`, `clampSize`.

`frontend/src/App.tsx`
- `clickThroughLocked` initialised from persisted config and written back on `Ctrl+Shift+X`.
- Locked idle state no longer un-ignores on hover.
- Honest status copy for connecting / starting / crashed / degraded / simulator / stale.

`frontend/src/components/ExpandedPanel.tsx`
- Renders the provided `statusMessage` instead of a hardcoded "Waiting for telemetry...".

## 5. Files modified

```
frontend/electron/main.ts
frontend/electron/configManager.ts
frontend/electron/windowGeometry.ts        (new)
frontend/src/App.tsx
frontend/src/components/ExpandedPanel.tsx
frontend/package.json                      (0.4.1, test:geometry)
frontend/test/windowGeometry.test.mjs      (new)
docs/WINDOWS_USER_GUIDE.md                 (new)
CHANGELOG.md
docs/SINA_WINDOWS_DESKTOP_ACCEPTANCE_AND_RELEASE_FINALIZATION_REPORT.md (new)
```

No Python engine files were changed in this pass; no UI redesign.

## 6. Tests added

`frontend/test/windowGeometry.test.mjs` — 9 cases, run with `node --test` against the esbuild output:
secondary-display preservation, negative coordinates, unplugged display, oversized window, edge clamping, largest-overlap selection, union with negative/tall monitors, work-area offset centring, size clamping (including `NaN`/`Infinity`).

## 7. Test results

| Check | Result |
|---|---|
| `pytest -q` | **774 passed, 16 subtests**, 22.9 s |
| `npm run test:geometry` | **9 passed**, 0 failed |
| `tsc --noEmit` | pass |
| `vite build` | pass |
| esbuild main + preload | pass |
| `electron-builder --win` (nsis + portable) | pass |

## 8. Installer validation — **Verified**

`SINA Setup 0.4.1.exe` (166,526,929 B), silent install to `…\Temp\SINA Install Test` (path with spaces):

- Installer exited 0; `SINA.exe` (190,557,184 B), `Uninstall SINA.exe`, `resources\python\python.exe`, `resources\engine\models\yolov8n.onnx` all present.
- Start-menu shortcut `…\Programs\SINA.lnk` and desktop shortcut `SINA.lnk` created.
- Launched **via the Start-menu shortcut**; HUD appeared at the restored position `292,200`.
- Running engine: `…\SINA Install Test\resources\python\python.exe …\SINA Install Test\resources\engine\main.py --telemetry-port 8765 … --parent-pid 4512 --headless --webcam 0 --detector auto`.
- `/health` → `{"ok": true}`.
- `WM_CLOSE` → 0 `SINA.exe`, 0 engine processes, port 8765 closed.
- Silent uninstall removed the install directory **and both shortcuts**; `%LOCALAPPDATA%\SINA-Notch\sina-config.json` was preserved (documented policy).
- Not tested: installer UI pages, upgrade-over-0.3.0, install with a system-wide (per-machine) flag, behaviour after a Windows restart, SmartScreen (unsigned).

## 9. Portable validation — **Verified**

`SINA 0.4.1.exe` (150,900,677 B) copied to `…\Temp\SINA Portable Test\SINA portable.exe` (spaces):

- Launched; first window took ~40 s because the portable launcher extracts ~190 MB to `%TEMP%`.
- Engine resolved to `…\Temp\3Moca5P34ZBxQKWDkjJSW7mC9hb\resources\python\python.exe` with the bundled engine; `--parent-pid 17208`.
- `/health` → `{"ok": true}`; total Electron RSS 438.8 MB.
- `WM_CLOSE` → 0 processes, engine gone, port closed, **temp extraction directory removed**.
- Configuration shared with the installed build via `%LOCALAPPDATA%`, as documented.

## 10. Runtime independence — **Verified**

Bundled interpreter executed with a stripped environment (`PATH=C:\Windows\System32;C:\Windows`, no `PYTHONPATH`, no venv, no MSYS2/Git/Node):

```
exe     …\win-unpacked\resources\python\python.exe
version 3.13.9
numpy   2.5.5
cv2     5.1.0
pyttsx3 importable
```

Installed and portable runs above both used the bundled interpreter from paths containing spaces; no developer directory appeared in any command line. `SINA.exe` file version reports `0.4.1`.

Not tested: a genuinely separate clean machine/VM; Visual C++ runtime absence; a user account without local-app-data write access.

## 11. Overlay interaction validation

| Check | Result |
|---|---|
| Idle click-through active | **Verified** — `WS_EX_TRANSPARENT` set; `WindowFromPoint` at the pill's centre returns the app *behind* it (`brave`), not SINA |
| Click-through follows config | **Verified** by persistence + state machine; `Ctrl+Shift+X` writes `clickThroughOnIdle` |
| Expanded panel is interactive | **Verified** indirectly: after expansion `WS_EX_TRANSPARENT` is cleared by the same code path (`isExpanded → setIgnoreMouseEvents(false)`) |
| Startup focus | **Verified** — foreground stayed on the previous app (`brave`, later `Freebuff`) in all launches |
| Drag | **Partially verified** — the pill is a `-webkit-app-region: drag` surface; position can be set programmatically and is persisted/restored. A real pointer drag was **not** performed (no synthetic input by policy) |
| Position persistence | **Verified** — seeded `{300,200}`, restored `y=200` exactly and the horizontal offset matched the pill size after the constants were aligned; survives full close |
| Anchor stability across expand | **Verified** — expanded rect `192,200,440×660` from anchor `292,200` (no vertical drift) |
| Always-on-top | **Verified** — `WS_EX_TOPMOST` true in every state |
| Alt+Tab / taskbar | Not tested; the app intentionally remains a normal taskbar window so it cannot become unreachable |

## 12. Multi-monitor validation — **Simulated**

One physical display was available. The geometry that previously produced off-screen placement is covered by 9 unit tests: saved positions on a second display, negative coordinates, unplugged-monitor fallback, edge clamping, union of displays, and work-area offsets. The main process now uses those functions for create/resize/restore and for display add/remove/metrics events. **Physical two-monitor behaviour remains unverified.**

## 13. DPI / scaling validation — **Not tested**

No scaling change was applied to the machine. Placement uses Electron's DIP coordinate space throughout (including `workArea` offsets), and the window is sized in DIPs, so 100–200 % scaling should not change logical bounds. Verify manually at 125 %/150 % before claiming support.

## 14. Risk / perception correctness

- Detection alone does not imply collision; distance + threshold drive the ladder.
- Missing/stale/unknown distance yields `UNAVAILABLE` (conservative MEDIUM when it matters), never silently safe.
- TTC requires APPROACHING with a closing rate ≥ 0.1 m/s plus hysteresis.
- Mock distances remain `SIMULATED` end-to-end (`(SIM)` in the HUD, provenance in risk reasons), and a live camera with mock depth **does not speak a number** — confirmed in the packaged log: `Audio | STOP | "Person ahead. Please stop."`.
- Speech remains rate-limited/de-duplicated by the existing announcer; simulated-distance suppression is covered by `tests/test_audio_provenance.py`.
- Unchanged this pass: the ladder, thresholds and detector behaviour.

## 15. Performance measurements

| Metric | Value |
|---|---|
| Engine ready (`/health` ok) after installed launch | ≈ 20–28 s (cold; includes ONNX load and one-time SAPI/comtypes module generation) |
| Portable launch to visible HUD | ≈ 40 s (includes ~190 MB extraction) |
| Portable total Electron RSS | 438.8 MB |
| Headless engine throughput (earlier measurement, unchanged code) | ~20 FPS at 640×480 with ONNX CPU |
| Shutdown to zero processes | ≤ 5 s |

No 30-minute soak run was performed. Cold-start latency is the most user-visible cost; the HUD now reports the exact stage instead of showing fabricated data, and a 15-attempt (~30 s) grace period prevents the simulator from appearing during startup.

## 16. Security review

- `contextIsolation: true`, `nodeIntegration: false`, sandbox false (preload needs `ipcRenderer`).
- Renderer has no shell/fs access; `openExternal` restricted to http/https.
- IPC now validates window sizes and config patches; `setIgnoreMouseEvents` requires a boolean.
- Bridge remains loopback-only with a per-run bearer token; Host/Origin checks unchanged.
- Residual: the token is passed as a command-line argument, visible to the same user via process inspection. Acceptable for a single-user desktop tool; documented.
- No secrets in the repo; engine log excludes the token.

## 17. Known limitations

- Installer and binaries are unsigned (SmartScreen warning).
- No calibrated metric depth; OAK-D stereo untested.
- Distances on the default build are `SIMULATED`.
- Risk thresholds are development values; not a safety device.
- Cold start is 20–40 s.
- Idle click-through is strict: a locked pill cannot be clicked, so `Ctrl+Shift+Space` is required to expand. Documented in the user guide.

## 18. Unverified tests

- Physical pointer drag of the HUD; clicking a control with a real mouse.
- Alt+Tab ordering and focus return after interacting with the HUD.
- Physical multi-monitor moving/removal, and DPI scaling at 125–200 %.
- Installer GUI, upgrade-over-0.3.0, install-after-reboot, per-machine install.
- Clean Windows VM without Python.
- 30-minute stability soak.
- OAK-D stereo and calibrated distance.

## 19. Release artifacts

| Artifact | Size (bytes) | Built |
|---|---|---|
| `frontend/release/SINA Setup 0.4.1.exe` | 166,526,929 | 11:59 |
| `frontend/release/SINA 0.4.1.exe` (portable) | 150,900,677 | 12:03 |
| `frontend/release/win-unpacked/SINA.exe` | 190,557,184 | 11:59 |
| 0.1.0–0.4.0 installers/portables | unchanged | earlier |

## 20. Git commits

Local commits only (see `git log`): overlay/window/IPC hardening, geometry tests, version bump, and documentation. Nothing was pushed or published.

## 21. Final acceptance classification

**C. INTEGRATED — HARDWARE VALIDATION PENDING.**

The packaged application now passes install, shortcut launch, bundled-runtime, telemetry, click-through, position-restore, clean-shutdown and uninstall checks in the tested configuration, and the portable build passes the same lifecycle checks from a path with spaces. It is still **not** D because the following are unverified: physical pointer drag and click interaction, Alt+Tab/focus return, real multi-monitor and DPI scaling, a clean machine/VM run, installer upgrade path, and OAK-D/calibrated distance.

## 22. Exact remaining blockers to D

1. Clean Windows VM (no Python, no dev tools) install + live webcam run.
2. Physical two-monitor test: move, unplug, reconnect, negative-coordinate display, restore.
3. 125 % / 150 % scaling test: size, hitboxes, clipping.
4. Real pointer drag + Alt+Tab/focus-return test.
5. Installer GUI/upgrade test from 0.4.0 → 0.4.1.
