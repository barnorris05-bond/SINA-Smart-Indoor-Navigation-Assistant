# Liquid Glass UI integration

Status: implemented in the working tree of `frontend/` (uncommitted).
Scope: the Electron HUD, the Vercel/Vite browser simulator and the packaged
Windows app share one renderer, so all three get the same change.

## 1. What was installed

| Item | Version | Kind |
| --- | --- | --- |
| `liquid-glass` registry block | current as of 2026-12-12 | source files, copied verbatim |
| `@ui-sdk/core` | `0.1.0-beta.13` | runtime dependency (button + segmented-control behaviour) |
| `@ui-sdk/react` | `0.1.0-beta.13` | runtime dependency |
| `tailwindcss` | `4.3.5` | dev dependency (build-time CSS) |
| `@tailwindcss/vite` | `4.3.5` | dev dependency (Vite plugin) |

No animation library, icon package or second component library was added.
`lucide-react` was already present.

## 2. Official source

- Documentation: <https://liquidglass.onemorethink.dev/docs/installation>
- Registry: <https://liquidglass.onemorethink.dev/r/liquid-glass.json>
- Repository: <https://github.com/bilalgursen/liquid-glass>
- Installation used: `npx shadcn@4.24.1 add https://liquidglass.onemorethink.dev/r/liquid-glass.json`

The registry's own rules are followed: the files in `src/components/liquid-glass/`
are installed by the CLI and are customised only through props and classes. Do
not edit them; re-run the command to update, then re-check the integration
points listed in section 4. The CLI strips the leading comments and the
`'use client'` directives while it writes the files; a review compared all 38
files with the registry response and found the code identical after removing
those comments (13 files byte-identical, 25 differ only by that header).

## 3. Components integrated

| Component | Where | Why |
| --- | --- | --- |
| `GlassTabs` | `src/components/ContextSelection.tsx` | depth-provider switch (mock / monocular / oak). A segmented control is exactly this control. |
| `GlassButton` | `src/components/CameraPermissionBanner.tsx` | the primary `Retry` action and the `Help` link (`asChild`). |
| `GlassButton` | `src/components/StateIndicator.tsx` | `Restart Engine`, the only async engine command in the HUD. |
| `GlassCard` | `src/components/ExpandedPanel.tsx` | the spoken-alert feed, the one block in the HUD that holds a list of content. |

Deliberately not integrated:

- `GlassBadge` — its text flows continuously (a marquee). Safety status must not
  move, so SINA keeps its static status pills.
- `GlassDialog`, `GlassPopover`, `GlassMenu`, `GlassSearch`, `GlassInput`,
  `GlassSelect`, `GlassToaster`, `GlassAccordion`, `GlassSlideToConfirm` — SINA
  has no matching workflow. Adding one would be new UI, not an upgrade.
- The notch capsule, decision pill, provenance badge, obstacle lanes and the
  diagnostics drawer keep their existing SINA styling. The task was to enhance
  the existing identity, not to replace it.

## 4. Directory structure

```
frontend/
  components.json                  shadcn configuration (new)
  src/
    components/
      liquid-glass/                official files, verbatim (38 files)
      Notch.tsx                    integration point A
      ExpandedPanel.tsx            integration point B (GlassCard)
      ContextSelection.tsx         integration point C (GlassTabs)
      CameraPermissionBanner.tsx   integration point D (GlassButton, asChild)
      StateIndicator.tsx           integration point E (GlassButton)
    styles/
      app.css                      the only stylesheet entry point (new)
      notch.css                    unchanged rules, now imported into `sina`
      sina.css                     unchanged rules, now imported into `sina`
      tokens.css                   unchanged SINA design tokens
```

`src/App.tsx` imports `./styles/app.css` and nothing else from `styles/`.

## 5. Tailwind and shadcn configuration

- Tailwind v4 with the official Vite plugin (`tailwindcss()` in `vite.config.ts`).
- `components.json` keeps the existing aliases: `@/*` → `src/*`,
  components → `src/components`, no `ui` reorganisation, no second alias system.
- No `tailwind.config.js`: v4 is CSS-first.
- `src/styles/app.css` declares the layer order
  `theme, base, sina, components, utilities` and imports:
  - `tailwindcss/theme.css` → `theme`
  - `tailwindcss/preflight.css` → `base`
  - `tailwindcss/utilities.css` → `utilities`
  - `./notch.css` and `./sina.css` → `sina`

Why layers: the glass components are styled with Tailwind utilities. SINA's
1,700 lines of hand-written CSS must not be rewritten, and it must not beat
those utilities. Putting SINA in a lower layer does both. Preflight sits in
`base`, below `sina`, so it normalises bare `<button>` elements for the glass
components without overriding any SINA rule.

`html { line-height: normal }` in `base` restores the line-height SINA was laid
out with; preflight's `1.5` changed text-block heights.

`@custom-variant dark (&:where(.dark, .dark *))` plus `class="dark"` on `<html>`
in `index.html` makes the official components use their dark material in every
mode. Tailwind v4's default `dark:` is the OS media query, which would make the
HUD light on a light desktop.

## 6. Styling conventions

- New SINA UI keeps the `sina` layer and the existing class names.
- Glass components are styled with props first (`material`, `size`, `tint`,
  `blur`, `pull`) and with utility classes second.
- SINA colours stay in `tokens.css`. The few class overrides used on glass
  components are arbitrary values that match those tokens, for example
  `bg-[#1e3a5f]` for the primary Retry button.
- Keep `-webkit-app-region: drag` off anything interactive; the notch rules
  already list `button` and `[role="button"]` as `no-drag`.

## 7. Transparency requirements (do not regress)

- `electron/main.ts` keeps `transparent: true`, `frame: false`,
  `backgroundColor: '#00000000'`, `hasShadow: false`.
- `body.is-electron` must keep `background: transparent !important`.
- The web-mode background gradient only applies to `body.is-web` /
  `body:not(.is-electron)`.
- Do not add a full-screen backdrop filter, an opaque overlay, or a background
  on `html`/`body`/`#root` in Electron mode.
- Preflight sets no background on root elements, so importing it is safe.
- Write `-webkit-backdrop-filter` **before** `backdrop-filter`. The CSS
  minifier keeps only the last declaration of an alias pair; with the standard
  property first, the built CSS kept only the prefixed one and Chromium
  reported `backdrop-filter: none`, which removed the HUD blur. This was found
  by comparing the packaged build with the previous one and is now guarded by
  the contract test.
- `test/liquidGlass.test.mjs` fails if any of these invariants change.

## 8. WebGL requirements

- The components share one WebGL2 context (`src/components/liquid-glass/engine.ts`)
  and copy each result into a per-surface 2D canvas. A page of glass does not
  create one context per component.
- If WebGL2 is missing or the context is lost, every component falls back to its
  CSS look. No blank UI, no crash, no false "rendered" claim.
- The engine draws from a DOM snapshot, not the desktop. In Electron the
  transparent area has no pixels to bend, so the glass reads as a tinted dark
  surface. That is expected.
- `prefers-reduced-motion` freezes the springs; SINA's own `reduced-motion`
  class and hook are unchanged.

## 9. Browser and Electron differences

- Browser (`body.is-web`): no `window.electronAPI`, no engine, simulator
  telemetry. The installed components contain no Electron or Node imports
  (enforced by the contract test).
- Electron: same components, plus camera and engine commands. The glass
  components never call IPC themselves; SINA's handlers still own that.
- The camera banner only renders in Electron, so the browser simulator shows no
  glass buttons. That is the existing product behaviour.

## 10. Accessibility

- `GlassTabs` renders a real `radiogroup` with radio items, roving focus and
  `aria-label` (verified in the running app: role `radiogroup`, 3 items).
- `GlassButton` renders a `<button>` (or the child element with `asChild`) and
  sets pending/disabled semantics itself.
- `GlassCard` is a plain `div`; it does not add a landmark.
- Glass hosts (`GlassButton`, the `Help` link) get a 2 px blue outline on
  `:focus-visible`, from `app.css`. The engine drops the host's `box-shadow`
  once the canvas draws, so the component's own `focus-visible:ring-*` does not
  paint. Do not remove this rule: it is the only keyboard focus indicator on
  those controls.
- Every SINA accessible name that existed before is unchanged (`aria-label`,
  `title`, `role="alert"`, `aria-live`).
- Reduced motion is respected by the engine and by SINA's existing CSS.
- Contrast was checked visually on the dark HUD: white text on the glass
  surfaces, muted text kept for secondary labels only.

## 11. Performance

Measured on the production build of this working tree, not on a benchmark.

- Bundle after integration (production renderer, measured on this build):
  JavaScript `474,259 B` (gzip `158,677 B`), CSS `100,416 B`
  (gzip `18,005 B`). No before/after comparison was measured, so none is
  claimed; the increase comes from the shared WebGL engine and the UI SDK.
- Only the three imported components and their shared engine are in the bundle;
  unused registry components are tree-shaken.
- The engine keeps one WebGL context, holds one animation frame at a time, and
  stops drawing when a surface leaves the viewport.
- Extra canvases in the HUD: 1 for the segmented control, 1 for the alert card.
  There is no canvas in the collapsed pill or per status dot.

## 12. How to add another component

1. Read its page under <https://liquidglass.onemorethink.dev/> for props and
   behaviour, then install the single item:
   `npx shadcn@4.24.1 add https://liquidglass.onemorethink.dev/r/<name>.json`
2. Import it from `@/components/liquid-glass` (or a relative path inside `src`).
3. Style it with props; use utility classes only for placement and SINA colours.
4. Keep it out of the transparent areas: a glass surface on a transparent
   Electron pixel has nothing to refract.
5. Run `npm run typecheck`, `npm run build:renderer` and
   `npm run test:liquid-glass`.

## 13. How to run the checks

```bash
cd frontend
npm run typecheck
npm run build                 # renderer + electron
npm run test:liquid-glass     # layer, transparency, export and browser-safety contract
npm run test:geometry
npm run test:security
npm run test:simulator
npm run test:telemetry-state
npm run test:backend-api
npm run test:camera-diagnostics
npm run test:packaging-policy
npm run test:packaged-smoke -- <exe> <local-app-data> <port>
```

Manual visual check: `npx vite --host 127.0.0.1 --port 5173`, open
`http://localhost:5173/` in a WebGL-capable browser, and repeat with WebGL
disabled to see the CSS fallback.

## 14. Known limitations

- The official registry is a moving target. Updating it can change props; the
  contract test catches missing exports and Electron/Node leakage, not every
  prop change.
- `@ui-sdk/*` is `0.1.0-beta.13`. It is pinned by the registry, not by the
  project. Treat a version bump as a change that needs a fresh visual pass.
- The glass look cannot be verified without WebGL2 in the automated suite; the
  browser and packaged app checks are manual (documented in the report).
- No physical camera, OAK-D or USB 3.x test was done for this change. The
  integration does not touch capture code.

## 15. Rollback procedure

All changes are local and uncommitted. To return to the previous renderer:

```bash
cd frontend
git checkout -- package.json package-lock.json src/App.tsx vite.config.ts \
  src/components/ContextSelection.tsx src/components/CameraPermissionBanner.tsx \
  src/components/StateIndicator.tsx src/components/ExpandedPanel.tsx index.html
rm -rf src/components/liquid-glass src/styles/app.css components.json test/liquidGlass.test.mjs
npm install          # drops @ui-sdk/* and Tailwind
npm run build
```

`src/styles/notch.css`, `src/styles/sina.css` and `src/styles/tokens.css` were
not edited, so they need no rollback.
