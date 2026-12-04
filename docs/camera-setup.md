# Camera Setup Guide

This guide covers the two camera paths SINA supports and what has actually been
verified on Windows. Where a configuration has not been tested physically, it
says so.

## Two different cameras, two different capabilities

| | USB webcam (RGB) | OAK-D Lite (stereo) |
|---|---|---|
| Pixels | ✅ colour frames | ✅ colour frames |
| Distance | ❌ never | ✅ measured stereo depth |
| Depth badge | `DEPTH_DISABLED` / `UNAVAILABLE` | `DEPTH_AVAILABLE` / `DEPTH_OK` |
| Windows support | ✅ tested | ⚠️ requires USB 3.x + DepthAI; **not tested on Windows in this release** |

A USB webcam never produces a distance. SINA reports monocular/bbox proximity
as `SIMULATED` or `UNAVAILABLE`; it never presents an estimate as a
measurement. Do not expect webcam "depth" to behave like the OAK-D.

## Camera modes

Configured in `config/camera.py`:

| Mode | Behaviour |
|---|---|
| `AUTO` (default) | OAK-D first on Linux/macOS; USB first on Windows; USB fallback if OAK start fails |
| `OAK_ONLY` | Raises if OAK-D is unavailable |
| `USB_ONLY` | Uses a webcam; with `strict=False` (the app) stays alive and keeps looking |

## Selecting a camera

```powershell
python main.py --webcam 0          # USB camera at OpenCV index 0
python main.py --camera            # configured USB camera (config/camera.py)
python main.py --provider oak      # original OAK-D path
```

`USB_DEVICE_INDEX` in `config/camera.py` sets the default index.

**Indices are ordinal, not identities.** OpenCV numbers the capture devices the
driver exposes, in driver order. Index 0 is not permanently "the laptop camera":
plugging in a second camera, or removing one, can renumber the others. SINA
therefore

- reports the index it opened and the backend that delivered frames
  (`/status` → `device_index`, `backend_name`, `resolution`),
- never switches to a different index on its own when the requested one fails —
  a failure is reported for the index you asked for, with the indices that were
  actually detected listed alongside (`available_devices`),
- logs every successful open, so the physical camera used is identifiable.

To change camera at runtime (the HUD's Retry uses the same endpoint):

```powershell
curl -X POST http://127.0.0.1:8766/camera/select -H "Content-Type: application/json" -d '{"device_index":1}'
```

## Capture backends (Windows)

OpenCV can capture through Media Foundation (MSMF) and DirectShow (DSHOW).
SINA tries them in this order and keeps the first one that **delivers a frame**:

1. `CAP_MSMF` — preferred; the modern Windows pipeline.
2. `CAP_DSHOW` — fallback for drivers and virtual cameras that MSMF cannot stream.
3. `CAP_ANY` — OpenCV's own choice.
4. Preferred backend again with driver default mode (no requested resolution/FPS).

A handle that opens but produces no frame is released before the next backend is
tried, so a failed attempt cannot hold the device. The backend that actually
delivered frames is reported in `/status` (`backend_name`, plus `backend_attempts`
for the full sequence). Nothing claims support for a backend that has not been
observed working.

Measured on the acceptance machine (Windows 11 23H2-class build 26300,
ASUS FHD webcam):

| Backend | Opens | First frame | Resolution | Notes |
|---|---|---|---|---|
| `CAP_MSMF` | ✅ ~1.0–1.7 s | ✅ | 640×360 @30 | default path |
| `CAP_DSHOW` | ✅ ~2.0–3.7 s | ✅ | 640×360 @30 | slower open; used when MSMF is held |
| `CAP_ANY` | ✅ | ✅ | 640×360 @30 | resolves to MSMF here |

The requested 640×400 is clamped by the driver to 640×360; SINA reports what it
actually got. Pipeline throughput measured 21–27 fps for a 30 fps stream
(JPEG encode + detection loop share the budget).

## Camera permissions on Windows

SINA captures with **Python/OpenCV**, not with Chromium. An Electron or browser
permission dialog therefore has no effect on capture, and SINA does not display a
fake one.

What gates capture is the Windows camera privacy page:

**Settings → Privacy & security → Camera**

- **Camera access** (machine-wide)
- **Let apps access your camera** (packaged apps)
- **Let desktop apps access your camera** — the switch that covers SINA's Python
  capture

The HUD's permission banner has a **Camera settings** button that opens that page
directly (`ms-settings:privacy-webcam`). It is hidden in a plain browser, where no
Electron bridge exists.

What denial actually looks like (measured): the camera still appears in
enumeration, but every backend fails to open and OpenCV reports
`E_ACCESSDENIED` (`0x80070005`, printed as `-2147024891`). SINA classifies this as
`PERMISSION_DENIED` and the banner names the Settings path.

Windows 11 does not reliably honour a direct edit of the consent-store registry
values, so do not try to "fix" permissions with `regedit`; use Settings.

## Recovery

- **Camera unplugged / stream stops:** 10 consecutive read failures → the stream
  is withdrawn immediately (no stale frame is ever replayed). The subsystem waits
  5 s and retries, up to 3 attempts. On success it returns to `CONNECTED` and the
  HUD clears the banner; after 3 failures it reports `ERROR` with a classified
  cause.
- **Permission restored after SINA started:** the engine keeps running. Use the
  HUD's **Retry** (or `POST /camera/reset`) — no application restart is needed.
  Verified: after re-enabling camera access, `POST /camera/reset` on the same
  running engine returned to `CONNECTED` at 640×360.
- **Camera held by another application:** if another app holds the MSMF stream,
  SINA falls back to DirectShow and keeps working; the fallback is visible in
  `backend_name`. If every backend refuses, the banner says the camera is in use.
- **Camera absent at startup:** the engine still starts, the bridge stays up, and
  the status is `ERROR` / `DEVICE_NOT_FOUND` with the detected indices listed.

## Diagnostic commands

```powershell
# enumerate what OpenCV can open
.\.venv\Scripts\python.exe -c "from camera.detector import CameraDetector; print(CameraDetector().detect())"

# capture + backend + permission benchmark
.\.venv\Scripts\python.exe scripts\benchmark_usb_camera.py

# live status from a running engine (bridge on 8766 by default)
curl http://127.0.0.1:8766/status
```

## OAK-D Lite (stereo)

- USB 3.x port and cable required; stereo depth is disabled on USB 2.0.
- `pip install -r requirements-oak.txt` (or `pip install depthai`).
- `python main.py --provider oak` keeps the original DepthAI pipeline unchanged.
- Physical acceptance on Windows was **not run** in this cycle (no OAK-D Lite
  available); treat Windows OAK support as unverified rather than supported.

## Next steps

- [Windows Installation](windows-installation.md)
- [Troubleshooting Guide](troubleshooting.md)
- [Developer Camera API](developer-camera-api.md)
