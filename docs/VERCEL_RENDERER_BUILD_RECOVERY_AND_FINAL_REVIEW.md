# Vercel Renderer Build Recovery & Final Review

**Project:** SINA — Smart Indoor Navigation Assistant
**Repository:** `barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant`
**Failing deployment:** `main` @ `95831f5` ("build(release): ship the 0.4.2 Windows release candidate"), Production
**Reported error:** `Command "npm run build:renderer" exited with 1`
**Date:** 2026-12-01

---

## 1. Executive summary

| | |
|---|---|
| **What failed** | Vercel's Production build of `main`/`95831f5` |
| **Root cause** | The 0.4.2 release commit deleted `scripts`, `devDependencies` and the `build` (electron-builder) block from `frontend/package.json`. The command Vercel runs (`npm run build:renderer`) therefore did not exist. |
| **What was fixed** | Restored the complete `frontend/package.json` (scripts, devDependencies, engines, electron-builder config) at version 0.4.2, and made the Vercel install step reproducible (`npm ci`). |
| **Current status** | Renderer builds from a clean install with exit code 0; web renderer verified in a browser; Python and Electron validation pass. Not deployed — no push, and no Vercel dashboard access from this workspace. |

The failure was **not** a Vite, TypeScript, Electron-leak or dependency problem. The renderer source was intact and always built correctly. Only the manifest that tells npm *how* to build it was missing.

---

## 2. Root cause

### Exact failure

Vercel runs (from `frontend/`, per `frontend/vercel.json`, or via `cd frontend && …` from the root config):

```bash
npm run build:renderer
```

At commit `95831f5` that produced:

```
npm error Missing script: "build:renderer"
npm error
npm error To see a list of scripts, run:
npm error   npm run
```

exit code `1` — surfaced by Vercel as `Command "npm run build:renderer" exited with 1`.

### Evidence

`git show --stat 95831f5` reports the release commit touching four files, including:

```
frontend/package.json | 82 +--------------------
```

The committed manifest contained only identity fields and `dependencies`:

```json
{
  "name": "sina-notch-frontend",
  "version": "0.4.2",
  "private": true,
  "description": "SINA floating notch HUD: live navigation telemetry overlay (Electron + React + Vite)",
  "main": "dist-electron/main.js",
  "type": "module",
  "dependencies": {
    "lucide-react": "^1.16.0",
    "react": "^19.0.0",
    "react-dom": "^19.0.0"
  }
}
```

`frontend/package-lock.json` was **not** modified by that commit, so it still declared all nine devDependencies. That mismatch is itself a warning sign: the lockfile and the manifest described two different projects.

The previous working manifest (`9e4e46c:frontend/package.json`) had the whole `scripts` block (`dev`, `build:renderer`, `build:electron`, `build`, `start`, `electron:dev`, `typecheck`, `test:geometry`, `prepare:runtime`, `package`, `dist`), the `build` electron-builder section, and nine devDependencies. All of it was dropped in the release commit while bumping `0.4.1` → `0.4.2`.

### Reproduction performed

From a pristine export of `95831f5` (`git archive HEAD frontend`), in an empty directory:

| Command | Result |
|---|---|
| `npm ci` | exit 0, but installed only **4 packages** (react, react-dom, lucide-react, scheduler) — no vite, no typescript |
| `npm run build:renderer` | exit **1**, `npm error Missing script: "build:renderer"` |

This reproduces the Vercel log exactly. Even if the script had been present, the renderer could not have been built because Vite and TypeScript were not installable from that manifest.

### Why the local machine kept working

`frontend/node_modules/` was already populated from earlier work, and the packaging run that produced the 0.4.2 installers happened on this machine with the pre-loss manifest still on disk. The regression was invisible locally and only became fatal in a fresh CI install.

---

## 3. Implementation changes

### Modified files

| File | Change |
|---|---|
| `frontend/package.json` | Restored the full manifest at version **0.4.2**: `scripts` (including `build:renderer`, `build:electron`, `typecheck`, `test:geometry`, `package`, `dist`), the `electron-builder` `build` block, all nine `devDependencies`, and a new `engines.node` floor of `>=20.19.0`. Version stays 0.4.2. |
| `vercel.json` (repo root) | `installCommand: "cd frontend && npm ci"`, `buildCommand: "cd frontend && npm run build:renderer"`. Output directory (`frontend/dist`) and the SPA rewrite are unchanged. |
| `frontend/vercel.json` | Added `installCommand: "npm ci"` so the frontend-rooted deployment installs from the lockfile. Everything else unchanged. |
| `frontend/src/styles/notch.css` | Pre-existing uncommitted responsive fix for the web navbar (`@media (max-width: 440px)` → wrap). Kept as found; it is what makes the 390 px layout below render correctly. |
| `CHANGELOG.md` | New entry recording the manifest loss, the restore and the Vercel install change. |

### Files added

| File | Purpose |
|---|---|
| `docs/VERCEL_RENDERER_BUILD_RECOVERY_AND_FINAL_REVIEW.md` | This report. |

### Not changed, deliberately

- **Renderer source, components, hooks, styles, telemetry and provenance logic** — never broken; no edit needed.
- **Electron `main.ts`, `preload.ts`, `engineSupervisor.ts`, `configManager.ts`, `windowGeometry.ts`** — untouched (confirmed empty `git status` for `frontend/electron`).
- **Version 0.4.2 and the release artifacts** — kept; the 0.4.2 installers were *not* rebuilt, because they were produced from correct source and remain valid.
- **`frontend/package-lock.json`** — untouched and proven in sync (clean-room `npm ci` succeeds).
- **No dependency upgrades, no framework change, no file deleted.**

### Dependency changes

None. The only dependency-related act was restoring declarations the lockfile already contained, which returns the project to the state the lockfile describes.

---

## 4. Verification

All commands were executed in `C:\Users\Norris\Projects\SINA-Smart-Indoor-Navigation-Assistant` unless noted.

| # | Command | Environment | Result | Exit |
|---|---|---|---|---|
| 1 | `npm run build:renderer` (**at 95831f5**) | pristine export of the release commit | `npm error Missing script: "build:renderer"` | **1** |
| 2 | `npm ci` (**at 95831f5**) | pristine export | installed 4 packages only; no vite/typescript | 0 |
| 3 | `npx tsc --noEmit` | repaired manifest | no diagnostics | 0 |
| 4 | `npm run build:renderer` | repaired manifest | `vite v6.4.6`, 2212 modules, `dist/index.html` 0.64 kB, `index-*.css` 24.18 kB, `index-*.js` 265.44 kB, built in 6.40 s | **0** |
| 5 | `npm ci --no-audit --no-fund` | **clean room** (git tree of `95831f5` + repaired `package.json`, empty `node_modules`) | full install from lockfile | 0 |
| 6 | `npm run build:renderer` | **clean room**, same tree | identical asset hashes to #4 (`index-ABKrptSN.js`, `index-D6EOFZ2x.css`) | **0** |
| 7 | `npm run test:geometry` | repaired manifest | 9 tests, 9 pass, 0 fail | 0 |
| 8 | `npm run build:electron` | repaired manifest | `dist-electron/main.js` 30.6 kB, `dist-electron/preload.cjs` 2.5 kB | 0 |
| 9 | `./.venv/Scripts/python.exe -m pytest -q` | repo root | **774 passed, 16 subtests passed** in 48.65 s | 0 |
| 10 | `python -m compileall -q app audio camera depth navigation utils vision gui main.py` | repo root | no errors | 0 |
| 11 | Relative-import case audit (36 imports under `frontend/src`) | Linux-safety proxy | 0 mismatches | 0 |
| 12 | `git diff --check` | repo root | no whitespace/conflict errors | 0 |
| 13 | Browser run of `dist/` at 1280×800, 520×860, 390×844 | Chromium, local static server | see §4.1 | — |

### 4.1 Web renderer functional audit

The built `dist/` was served on `127.0.0.1:4173` and inspected in a real browser.

- **Mounts correctly**: full liquid-glass HUD, navbar, showcase cards and scenario switcher all render. No blank screen, no React error, no failed asset request (`index-*.css` and `index-*.js` both 200).
- **Honest state**: the aria live region announces `Navigation: Continue. Depth SIMULATED.`; the HUD carries a `SIMULATED` badge; the header badge reads `SPATIAL SIMULATOR`; the showcase reports `Source: In-Browser Simulator`, `Depth Provider: MOCK`; the panel status line reads `No engine connection — simulator data, not live telemetry.` No live-camera or real-depth claim is made.
- **Desktop-only affordances**: window controls (`minimize`/`close`), native resize and click-through are Electron-only paths (`window.electronAPI?` guards); in the browser the shell renders inside `.sina-web-layout` with the showcase instead, and the "restart engine" control is not offered.
- **Layout**: no horizontal overflow at any tested width — `scrollWidth` 1263 @1280, 503 @520, 374 @390, all ≤ viewport. Navbar wraps below 440 px; the HUD shell scales to 342 px at 390 px; no element exceeded the viewport right edge at 520 or 390; no clipped or overlapping content.
- **Console**: the only messages were `GET http://127.0.0.1:8765/telemetry → ERR_CONNECTION_REFUSED`, expected on this machine (loopback origin, no engine running). On a public origin `shouldAutoConnect()` returns `false` (hostname is not `localhost`/`127.0.0.1`, no `?bridge=`, no `SINA_TELEMETRY_BASE`, no `VITE_TELEMETRY_URL`), so the simulator starts immediately and **no loopback request is made** — the Vercel deployment will not emit those errors.
- **Visual inspection caveat**: the browser panel's capture area is 540 device px wide, so wide-viewport screenshots are cropped on the right. Layout correctness was therefore established from measured geometry (`getBoundingClientRect`, `scrollWidth`) rather than from a full-width image.

---

## 5. Vercel configuration

Both configuration files now describe the same build, so either deployment layout works.

**If the project Root Directory is the repository root** (`vercel.json` at root is authoritative):

| Setting | Value |
|---|---|
| Install Command | `cd frontend && npm ci` |
| Build Command | `cd frontend && npm run build:renderer` |
| Output Directory | `frontend/dist` |
| Framework Preset | Other (no root `package.json`, so no framework is auto-detected) |
| Node.js Version | 22.x (dashboard setting; must satisfy `engines.node >= 20.19.0`) |
| Rewrites | all paths → `/index.html` |

**If the project Root Directory is `frontend`** — which is what the failing deployment suggests, because Vercel reported the bare command `npm run build:renderer` rather than the root config's `cd frontend && …` string — `frontend/vercel.json` applies:

| Setting | Value |
|---|---|
| Root Directory | `frontend` |
| Install Command | `npm ci` |
| Build Command | `npm run build:renderer` |
| Output Directory | `dist` |
| Framework Preset | Vite |
| Node.js Version | read from `frontend/package.json` `engines.node` → 22.x satisfies it |

**Required environment variables:** none. `VITE_TELEMETRY_URL` / `VITE_TELEMETRY_TOKEN` are optional and are **not** needed for a demo deployment; setting `VITE_TELEMETRY_URL` would make the public site try to reach that bridge. Do not set it on Vercel. No secret is referenced by the renderer build.

**`npm warn Unknown env config "cache-dir"`:** this is npm 11 warning that the build environment exports `npm_config_cache_dir` (npm 11 removed the hyphenated `cache-dir` config in favour of `cache`). It is not produced by this repository — there is no `.npmrc` at the repo root or in `frontend/` — and it does not influence the build. It is unrelated to the failure and cannot be silenced from the repository; it can be ignored, or removed by unsetting `NPM_CONFIG_CACHE_DIR` in the project's environment variables.

**Assets and routing:** `vite.config.ts` uses `base: './'`, which is required for Electron `file://` loading and resolves correctly when the site is served from `/`. The existing rewrites run after the filesystem pass, so hashed assets are served directly and only unknown paths fall back to `index.html`.

---

## 6. Desktop regression audit

| Area | Check | Result |
|---|---|---|
| Electron sources | `git status --short frontend/electron` after all work | empty — no file touched |
| Main/preload compilation | `npm run build:electron` | 0, both bundles emitted |
| Renderer type check (covers `src/` **and** `electron/`) | `tsc --noEmit` | 0 diagnostics |
| Window geometry (clamping, anchor, multi-display) | `npm run test:geometry` | 9/9 pass |
| Packaging configuration | `frontend/package.json` `build` block restored byte-for-byte identical to the one that produced the 0.4.2 artifacts | matches |
| Release artifacts | `frontend/release/*.exe` | 0.1.0 → 0.4.2 installers and portables all present; `SINA Setup 0.4.2.exe` (166,527,021 B) and `SINA 0.4.2.exe` (150,895,525 B) untouched |
| Python engine | `pytest -q`, `compileall` | 774 passed / 16 subtests; compileall clean |
| Web/desktop separation | `window.electronAPI` guards, `body.is-electron` vs `body.is-web`, no `electron`/`fs`/`path` import in `frontend/src` (grep) | clean |

The desktop application is unaffected: the change is a manifest restored to the exact content it had before the release commit, which is the content that produced the shipped 0.4.2 installers.

Not rebuilt: installers. Rebuilding them would only produce byte-identical inputs with fresh timestamps, and the task explicitly protects the existing release candidate.

---

## 7. Known limitations

1. **Not deployed.** No push, no production deployment, no Vercel dashboard access. Verification is a local production build plus a clean-install reproduction, not a green Vercel deployment.
2. **Public-origin behaviour is established by code path, not by visiting a public host.** `shouldAutoConnect()` returns `false` for non-loopback origins; that branch was read, and the resulting demo UI was observed on loopback, but the site was not served under a public hostname locally.
3. **The clean-install build ran on Windows, not Linux.** Linux-only hazards were covered by an import case audit (36 relative imports, 0 mismatches) and by the absence of native/Node-only imports in `frontend/src`; a native Linux build was not executed.
4. **`npm ci` on Vercel will still download the Electron binary** (~100 MB) because `electron` is a devDependency used for type-checking `frontend/electron`. It is slow but was proven to work; it does not affect the emitted web bundle, which contains no Electron code.
5. **Screenshot capture is limited to 540 device px** in the browser panel, so wide-viewport visual evidence is geometry-based (see §4.1).
6. **Vercel dashboard settings** (Root Directory, Node.js Version) cannot be read or changed from here; §5 states the required values.
7. **Hardware paths** (OAK-D depth, multi-monitor overlay, installer upgrade from 0.4.1) remain unverified on this machine and are out of scope for this renderer repair.

---

## 8. Final-review checklist

- [x] Root cause identified with a reproduction at the failing commit
- [x] `frontend/package.json` restored (scripts, devDependencies, electron-builder config, engines) at 0.4.2
- [x] `npm run build:renderer` passes locally — exit 0
- [x] Production output present in `frontend/dist` (index.html + hashed CSS/JS)
- [x] Clean-room `npm ci` + `build:renderer` passes with identical asset hashes
- [x] TypeScript clean; no unresolved imports; no case mismatches; no missing assets
- [x] Web renderer mounts and reports simulated data honestly; no blank screen; no overflow at 1280/520/390
- [x] No Electron/Node-only module in the web renderer
- [x] Vercel install/build/output configuration documented for both root layouts
- [x] Python suite (774 tests + 16 subtests) and compileall pass
- [x] Electron main/preload compile; geometry tests pass; engine sources untouched
- [x] 0.4.2 release artifacts preserved, not rebuilt
- [x] `git diff --check` clean; only the intended files modified
- [ ] Commit the repaired manifest and configs (not done — no commit authority in this task)
- [ ] Push, then confirm the Vercel Production deployment for `main` turns green
- [ ] After the first successful deployment, load the public URL once and confirm no console errors

**Exact next action:** commit `frontend/package.json`, `vercel.json`, `frontend/vercel.json`, `frontend/src/styles/notch.css`, `CHANGELOG.md` and this report, then push `main` so Vercel rebuilds `95831f5`'s successor with a manifest that actually contains `build:renderer`.
