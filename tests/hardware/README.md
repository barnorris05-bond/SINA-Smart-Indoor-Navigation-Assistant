# tests/hardware/

Manual OAK-D diagnostic probes. **Nothing here runs in the offline suite.**

Every script in this folder is a hardware action at *import* time: it imports
`depthai`, builds a stereo pipeline, opens `dai.Device()`, or flips
`ENABLE_STEREO_HARDWARE`. That is why

- `tests/conftest.py` refuses to collect this directory (pytest would import
  the module before any `-m "not hardware"` filter could apply), and
- the modules are named `probe_*.py`, so `python -m unittest discover` (which
  matches `test*.py`) cannot import them either.

Each module also declares `pytestmark = pytest.mark.hardware`.

## Running a probe

From the repository root, as a module (so `camera/`, `depth/` and `config/`
import normally):

```bash
./.venv/Scripts/python.exe -m tests.hardware.probe_device_connection
./.venv/Scripts/python.exe -m tests.hardware.probe_depth_stream --preview
./.venv/Scripts/python.exe -m tests.hardware.usb_stereo_probe
```

Hardware prerequisites:

- a genuine **USB 3.x** port and cable (USB 2.0 is a hard failure here, not a
  degraded mode), and
- the extras installed: `pip install -r requirements-oak.txt`.

## Inventory

| Probe | Purpose |
|---|---|
| `probe_device_connection.py` | does `dai.Device()` enumerate at all |
| `probe_boot_device.py` | bootloader-state recovery path |
| `probe_depth_stream.py` | live depth frames (mutates the stereo flag on import) |
| `probe_live_rgb.py` | RGB stream only |
| `probe_minimal_stereo.py`, `probe_official_stereo*.py` | minimal stereo bring-up variants |
| `probe_queue_order.py` | queue ordering / timestamp monotonicity |
| `probe_rgb_camera.py`, `probe_rgb_pipeline.py`, `probe_rgb_stream.py` | RGB pipeline variants |
| `probe_stereo_depth.py`, `probe_stereo_pipeline.py` | stereo depth variants |
| `probe_mono_only.py`, `probe_depth_only.py` | single-stream sanity |
| `probe_oak_stereo_diagnostic.py` | the budgeted stereo bring-up diagnostic |
| `inspect_*.py` | one-off introspection during bring-up |
| `simple_connect.py`, `simple_device_test.py`, `recover_device.py` | earliest smoke scripts, kept as history |
| `usb_stereo_probe.py` | USB link-speed check |

`tests/smoke_tts.py` (speech device smoke test) stays at `tests/` root: it
needs an audio device, not a camera, and matches no test pattern.
