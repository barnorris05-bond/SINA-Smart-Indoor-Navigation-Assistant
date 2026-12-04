# SINA GUI Overview

## Architecture

SINA's GUI is an Electron application wrapping a React renderer. The two communicate via a secure IPC preload bridge. All network connections are loopback-only.

```
┌────────────────────────────────────────────────────┐
│  Electron Main Process                              │
│  frontend/electron/main.ts                         │
│                                                     │
│  - Window management (notch pill, overlays)         │
│  - EngineSupervisor: starts/stops Python engine     │
│  - ConfigManager: persists HUD preferences          │
│  - CSP: allows ws://127.0.0.1:8765 & :8766 only    │
└────────────────┬──────────────────────────────────┘
                 │ contextIsolation + preload.cjs
┌────────────────▼──────────────────────────────────┐
│  React Renderer (Vite + TypeScript)                │
│  frontend/src/                                      │
│                                                     │
│  Notch.tsx           — collapsed pill               │
│  ExpandedPanel.tsx   — hazard + status panel        │
│  StateIndicator.tsx  — decision / provenance badges │
│  CameraStatusIndicator.tsx — camera backend badge   │
│  CameraPermissionBanner.tsx — permission guidance   │
│  LiquidWakeOverlay.tsx  — full-screen wake state    │
│  ContextSelection.tsx   — region selection overlay  │
└────────────────┬──────────────────────────────────┘
                 │ WebSocket (ws://127.0.0.1:xxxx)
┌────────────────▼──────────────────────────────────┐
│  Python Engine                                      │
│                                                     │
│  Port 8765  app/telemetry_bridge.py                │
│             ← TelemetryPublisher streams frames     │
│                                                     │
│  Port 8766  ipc/bridge.py (CameraBridge)           │
│             ← CameraSubsystem streams status        │
└────────────────────────────────────────────────────┘
```

## HUD states

| State | Visual | Trigger |
|---|---|---|
| Idle | Collapsed pill, low opacity | No navigation event |
| Active | Expanded panel | Pipeline produces a decision |
| Wake | Full-screen overlay | Hotkey or first run |
| Context selection | Full-screen overlay | User selects camera region |
| Camera error | Permission banner below pill | Camera DISCONNECTED or ERROR |

## Camera status indicator

The `CameraStatusIndicator` component sits inside the collapsed pill and shows:

- **Green dot** — CONNECTED (USB or OAK-D)
- **Amber dot** — DISCONNECTED
- **Red dot** — ERROR (after 3 failed reconnect attempts)
- **Blue dot** — SIMULATED (no hardware, mock depth)

Hover reveals the FPS counter when connected.

## Permission banner

`CameraPermissionBanner` renders below the pill when the camera is DISCONNECTED or ERROR. It is dismissed by the ✕ button and does not reappear until the next session. It includes a **Retry** button (triggers `POST /camera/reset` on the IPC bridge) and a **Help** link to `docs/troubleshooting.md`.

## IPC channels

| Channel | Direction | Purpose |
|---|---|---|
| `engine:start / stop / restart` | Renderer → Main | Control Python engine |
| `engine:status-change` | Main → Renderer | Engine lifecycle events |
| `notch:resize` | Renderer → Main | Expand / collapse pill |
| `notch:set-ignore-mouse-events` | Renderer → Main | Click-through toggle |
| `config:get / set / reset` | Renderer → Main | Persist HUD preferences |

## Telemetry WebSocket schema

The renderer reads frames from `ws://127.0.0.1:8765/telemetry`. Each frame is a JSON object with `decision`, `obstacles`, `provenance`, `coverage`, and audit fields. See `frontend/src/types/notch.ts` for the full TypeScript type.

## Camera WebSocket schema

The renderer reads status from `ws://127.0.0.1:8766/ws/status`. Each message maps to `CameraState` in `frontend/src/types/camera.ts`.
