# SINA Notch Frontend

Floating Dynamic-Notch HUD for SINA (Electron + React + TypeScript + Vite, plain CSS tokens).
Derived from the `HackingClubSpectre_college_round` notch: same CSS tokens, morphing capsule,
liquid wake overlay, voice orb, waveform and Electron click-through shell.
Webcam head tracking, wake word and voice-OS commands were removed (not relevant to SINA).

## Run
```bash
cd frontend
npm install
npm run dev            # browser preview at http://localhost:5173
npm run electron:dev   # floating notch (builds first)
npm run typecheck && npm run build
```

## Modes
- **Demo:** no backend needed. A built-in simulator replays the five scenarios, and the
  diagnostics drawer labels it `Standalone demo` so simulated data is never read as live.
- **Live:** start SINA with the bridge (see INTEGRATION.md). The UI auto-connects to
  `http://127.0.0.1:8765/telemetry` and switches to live on the first frame; the simulator
  stops as soon as a stream attaches. Retries are 2 s and only one stream loop may exist at a
  time. Override the base URL with
  `localStorage.setItem('SINA_TELEMETRY_BASE', 'http://127.0.0.1:9000')`.
- **Stale:** when a live stream ends the HUD keeps the last frame, marks it `STALE`, withdraws
  the decision and shows `Waiting`. A live link is never downgraded to the simulator; in
  Electron the engine supervisor restarts the engine and the stream re-attaches by itself.
  The simulator is only entered before any live frame has ever arrived (15 failed attempts).

## UI
- Collapsed pill shows the current decision. `STOP` auto-expands the HUD; it auto-collapses
  6 s after the hazard clears (only if it opened automatically).
- Provenance badge: `MEASURED` / `SIMULATED` / `UNAVAILABLE` from the backend, `STALE`
  derived in the UI when no frame arrives for 1.5 s.
- Shortcuts: `Esc` collapse, `M` mute (when expanded), plus the Electron global hotkey.
- Demo-mode caveat: the simulator's decision thresholds are illustrative, not SINA's.
