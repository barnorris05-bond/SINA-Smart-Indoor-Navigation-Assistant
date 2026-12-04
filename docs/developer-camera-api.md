# Developer Guide — Camera API

## Overview

SINA exposes camera access through three layers:

```
CameraSubsystem (Python)
       ↓
CameraBridge / ipc/bridge.py  — HTTP + WebSocket on 127.0.0.1:8766
       ↓
useCameraStatus / React hooks — TypeScript
       ↓
CameraStatusIndicator / CameraPermissionBanner — React components
```

---

## Python layer

### CameraSubsystem (`camera/subsystem.py`)

```python
from camera.subsystem import CameraSubsystem
from config.camera import CameraMode

cam = CameraSubsystem(mode=CameraMode.AUTO, device_index=0)
cam.start()

frame = cam.get_rgb_frame()      # np.ndarray BGR888 or None
status = cam.get_status()        # 'CONNECTED' | 'DISCONNECTED' | 'ERROR'
detail = cam.get_status_detail() # dict with backend, fps, etc.
cam.stop()
```

**CameraMode values:**

| Value | Behaviour |
|---|---|
| `AUTO` | Try OAK-D first; fall back to USB; on Windows always starts with USB |
| `OAK_ONLY` | Raise `RuntimeError` if OAK-D not available |
| `USB_ONLY` | Raise `RuntimeError` if no USB cameras detected |

### CameraDetector (`camera/detector.py`)

```python
from camera.detector import CameraDetector
result = CameraDetector().detect()
print(result.usb_cameras)     # list of available int indices
print(result.oak_supported)   # bool
print(result.platform)        # 'windows' | 'linux' | 'darwin'
```

### NullDepthProvider (`depth/null_provider.py`)

Used automatically when the USB backend is active. Always returns `UNAVAILABLE` depth status and `None` frames. The navigation pipeline treats `UNAVAILABLE` as "no depth data", which is correct for a webcam with no stereo hardware.

---

## IPC bridge layer

### CameraBridge (`ipc/bridge.py`)

```python
from ipc.bridge import CameraBridge

bridge = CameraBridge(camera_subsystem, host="127.0.0.1", port=8766)
bridge.start()

# Optionally push frames from the pipeline loop:
bridge.publish_frame(bgr_frame)         # bytes → /ws/frames subscribers
bridge.publish_detection(detection_dict) # dict  → /ws/detections subscribers
bridge.publish_status(status_dict)       # dict  → /ws/status subscribers

bridge.stop()
```

**REST endpoints:**

| Method | Path | Body | Description |
|---|---|---|---|
| `GET` | `/health` | — | Liveness check |
| `GET` | `/status` | — | Full camera status JSON |
| `POST` | `/camera/start` | — | Start subsystem |
| `POST` | `/camera/stop` | — | Stop subsystem |
| `POST` | `/camera/reset` | — | Stop + start |
| `POST` | `/camera/select` | `{"device_index": N}` | Apply a device index and restart the camera |
| `POST` | `/camera/mode` | `{"mode": "AUTO"}` | Apply a CameraMode and restart the camera |

`/status` reports what the subsystem actually did, not what it intended:

| Field | Meaning |
|---|---|
| `status` | `CONNECTED` / `DISCONNECTED` / `ERROR` / `SIMULATED` |
| `backend` | `oak` / `usb` / `none` |
| `device_index` | index the subsystem is using (never silently changed) |
| `backend_name` | capture backend that delivered frames (`CAP_MSMF`, `CAP_DSHOW`, …) or `null` |
| `resolution` | `[w, h]` the driver actually negotiated |
| `negotiated_fps` | frame rate the driver reports for the stream |
| `backend_attempts` | `[{backend, opened, frames, error}]` for every handle tried during the last start |
| `fps_capture` | measured pipeline FPS (30-frame window) |
| `last_frame_age_s` / `last_frame_at` | age of the newest frame; `null` before the first one |
| `available_devices` | indices enumeration could open |
| `error_code` / `error_hint` | classified failure and its remediation text |
| `retry_count` | reconnect attempts used (bounded at 3) |

Failure codes: `DEVICE_NOT_FOUND`, `DEVICE_BUSY`, `PERMISSION_DENIED`,
`DRIVER_ERROR`, `UNSUPPORTED_RESOLUTION`, `DEVICE_UNAVAILABLE`, `CV2_MISSING`,
`UNKNOWN_ERROR` (`camera/errors.py`).

A `camera=None` bridge (synthetic run) reports `SIMULATED` and answers camera
control endpoints with `409`.

**WebSocket channels:**

| Path | Message type | Description |
|---|---|---|
| `/ws/frames` | Binary JPEG | Adaptive-quality camera frames |
| `/ws/detections` | JSON | Detection events from the pipeline |
| `/ws/status` | JSON | Camera status updates |

The bridge sends the initial status to any `/ws/status` subscriber immediately on connect.

---

## TypeScript layer

### Types (`frontend/src/types/camera.ts`)

```typescript
import type { CameraState, CameraStatus, CameraBackend } from '../types/camera';
```

Key types:

- `CameraStatus` — `'CONNECTED' | 'DISCONNECTED' | 'ERROR' | 'SIMULATED'`
- `CameraBackend` — `'oak' | 'usb' | 'none'`
- `CameraState` — full status object including fps, retryCount, lastError

### Hook (`frontend/src/hooks/useCameraStatus.ts`)

```typescript
import { useCameraStatus } from '../hooks/useCameraStatus';

function MyComponent() {
  const camera = useCameraStatus();
  // camera.status, camera.backend, camera.fpsCapture, etc.
}
```

The hook connects to `ws://127.0.0.1:8766/ws/status`, maps the raw JSON to `CameraState`, and reconnects automatically with exponential backoff (1 s → 16 s).

### Components

```typescript
import { CameraStatusIndicator } from '../components/CameraStatusIndicator';
import { CameraPermissionBanner } from '../components/CameraPermissionBanner';

// In JSX:
<CameraStatusIndicator camera={cameraState} compact />
<CameraPermissionBanner camera={cameraState} onRetry={handleRetry} />
```

`CameraStatusIndicator` shows a colour-coded dot + label inside the HUD pill.  
`CameraPermissionBanner` renders only when status is `DISCONNECTED` or `ERROR`, with a Retry button and a troubleshooting link.

---

## Security notes

- The bridge binds **127.0.0.1 only**. The constructor rejects any other host.
- CORS accepts any loopback `http(s)` origin (Vite may pick any port); foreign
  origins and mismatched `Host` headers get `403`.
- The Electron CSP (`onHeadersReceived`) explicitly allows `ws://127.0.0.1:8766` and `http://127.0.0.1:8766` in `connect-src`. All other external connections remain blocked.
- No authentication token is required (loopback trust boundary), consistent with the existing telemetry bridge on port 8765.

---

## Adding a new REST endpoint

1. Add the path to the POST dispatch in `ipc/bridge.py` (stdlib server, no
   framework) and a method such as `_handle_my_action()`.
2. Validate the request body with the same helpers the existing routes use;
   unknown fields and wrong types return `400`.
3. Add a test under `tests/integration/test_camera_app_integration.py`, driving
   a real bridge instance on a free loopback port.

---

## Backend selection

`USBCameraProvider` opens backends in order (`CAP_MSMF`, `CAP_DSHOW`,
`CAP_ANY` on Windows) and accepts the first that **delivers a frame**, releasing
any handle that opened but stayed silent. If none stream, it retries the
preferred backend once with driver defaults and then reports a classified
failure. `backend_attempts` records every attempt, so a fallback is auditable
rather than invisible.

## Electron bridge for Windows settings

The HUD can open the Windows camera privacy page through a fixed-channel IPC
call, `notch:open-camera-settings` (main process opens
`ms-settings:privacy-webcam`; the renderer supplies no URL). The button is shown
only when the camera reports `PERMISSION_DENIED`, `DEVICE_BUSY` or
`DEVICE_UNAVAILABLE`, and only inside the desktop app.
