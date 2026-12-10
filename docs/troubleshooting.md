# Troubleshooting — SINA Smart Indoor Navigation Assistant

Camera problems are reported by the engine as a status plus a failure code. The
HUD banner shows that code's guidance, so start by reading what it says. This
page explains each code and what it was verified to mean on Windows.

| Code | Meaning | Typical cause |
|---|---|---|
| `DEVICE_NOT_FOUND` | No capture device at the requested index | camera unplugged, index wrong, device not exposed to OpenCV |
| `DEVICE_BUSY` | Device exists but will not stream / opens for no one | another app holding it, driver refusal |
| `PERMISSION_DENIED` | Windows privacy refuses access | camera privacy switches off |
| `DRIVER_ERROR` | Opened but never delivered a frame on any backend | driver fault, unsupported mode |
| `UNSUPPORTED_RESOLUTION` | Requested mode rejected | driver mode mismatch |
| `DEVICE_UNAVAILABLE` | Cannot separate busy / privacy / driver | no other evidence available |
| `CV2_MISSING` | OpenCV not installed | runtime packaging problem |

The engine never claims a code it cannot support: when the evidence does not
separate two causes it reports `DEVICE_UNAVAILABLE` rather than guessing.

---

## The HUD says "Windows is blocking camera access"

**Measured behaviour:** the camera is still listed (enumeration is not blocked),
but every capture backend refuses to open it. OpenCV reports
`E_ACCESSDENIED` (`0x80070005`, printed as `-2147024891`).

**Fix — use Settings, not the registry:**

1. Open **Settings → Privacy & security → Camera**. The HUD's *Camera settings*
   button opens this page.
2. Turn on **Camera access**, **Let apps access your camera**, and
   **Let desktop apps access your camera**.
3. Click **Retry** in the HUD.

No application restart is needed: the running engine reopens the camera on Retry.
Directly editing `ConsentStore` registry values is not reliable on Windows 11 and
is not a supported workaround.

---

## "No camera detected"

1. Confirm Windows sees the device: Device Manager → **Cameras** or **Imaging
   Devices**, no warning icon.
2. List what OpenCV can open:
   ```powershell
   .\.venv\Scripts\python.exe -c "from camera.detector import CameraDetector; print(CameraDetector().detect())"
   ```
3. If the camera is at another index, start with `--webcam <index>` or change
   `USB_DEVICE_INDEX`.
4. Indices are ordinal. After plugging or unplugging a camera, run the detector
   again — index 0 may now be a different physical device.
5. Some laptop IR cameras (Windows Hello) are enumerated by Windows but are not
   exposed as an OpenCV index; they report `DEVICE_NOT_FOUND` and cannot be used
   as a colour camera.

---

## "Camera is in use"

**Measured behaviour:** Media Foundation lets the second handle *open*, but
`ReadSample` fails with `0xC00D3704`, so no frame arrives.

SINA falls back to DirectShow for exactly this case and keeps streaming; the HUD
stays `CONNECTED` and `/status` reports `backend_name: CAP_DSHOW`. If both
backends refuse, close the other application (video call, browser tab, OBS,
virtual-camera driver) and click **Retry**.

---

## Camera stopped mid-session (unplug / driver reset / permission revoked)

The stream is withdrawn immediately: `/ws/frames` stops and the perception
pipeline receives no frames rather than a repeated last image. The engine then
retries after 5 s, up to 3 times (bounded — it never spins).

- Recovered within ~15 s → status returns to `CONNECTED` by itself.
- Still failing after 3 attempts → `ERROR`. Plug the camera back in / restore
  permission, then click **Retry**. The engine does not need a restart.

---

## Low frame rate

| Cause | Fix |
|---|---|
| USB 2.0 port or hub | Use a USB 3.0+ port directly |
| Other applications using the camera | Close them |
| Slow CPU / detection loop | Lower the requested resolution, or run `--headless` |
| DirectShow fallback active | Expected: DSHOW opens slower than MSMF; check `backend_name` |

Measured reference on the acceptance machine: 640×360 @30 negotiated, 21–27 fps
end-to-end through the JPEG bridge and detection loop.

---

## The browser preview shows "Simulator" instead of a camera

This is correct. The browser build (`npm run dev` opened in a browser) has no
Electron main process, so it starts no Python engine and no camera bridge. It
runs synthetic scenarios only.

- The top badge reads `BROWSER SIMULATOR`.
- The camera chip reads `Simulator` and the panel reads `Live camera: SIMULATED`.
- `Last frame … camera SIMULATED` is the capture-time state of a synthetic frame.
- There is no camera warning banner, because no hardware is expected.

A browser page cannot drive the Python camera engine. To use a real camera, run
the desktop app (`npm run electron:dev` or the packaged `SINA.exe`). The desktop
app starts the engine, connects to the bridge on `127.0.0.1:8766`, and reports
`CONNECTED` only after frames actually arrive.

If you opened the browser preview while the engine is running, it still shows
`Simulator`: the browser build deliberately never claims a physical camera.

---

## HUD shows "Camera offline" (bridge unreachable)

1. The bridge starts with the engine, on `127.0.0.1:8766` by default. Check it:
   ```powershell
   curl http://127.0.0.1:8766/health
   ```
2. If the engine was started with `--ipc-port 0`, no bridge is running.
3. If another process already owns 8766, the engine logs the bind failure and the
   HUD cannot connect. Close the other process or start with `--ipc-port <port>`.
4. No `aiohttp` is needed — the bridge uses the Python standard library only.

---

## OAK-D Lite not detected

1. Install DepthAI (`pip install -r requirements-oak.txt`).
2. Use a USB 3.x port and cable; stereo depth is disabled on USB 2.0.
3. Confirm the device appears in Device Manager.
4. Windows OAK-D support is **not verified** in this release — see
   [camera-setup.md](camera-setup.md).

---

## Still stuck?

Attach:

- the exact HUD banner text (it names the status code),
- `curl http://127.0.0.1:8766/status` output (includes `backend_name`,
  `backend_attempts`, `available_devices`),
- the engine log (`%LOCALAPPDATA%\SINA-Notch\logs\` when started by the desktop
  app, otherwise the terminal output),
- the detector command output above.
