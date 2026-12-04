# Windows Installation Guide

## Requirements

- Windows 10 or Windows 11
- Python 3.10 or later
- Node.js 22.12 or later
- 8GB RAM (16GB recommended)
- USB webcam or OAK-D Lite

## Installation Steps

### 1. Install Python

Download from [python.org](https://www.python.org/downloads/) and ensure "Add Python to PATH" is checked.

Verify:
```powershell
python --version
```

### 2. Install Dependencies

```powershell
cd path\to\SINA-Smart-Indoor-Navigation-Assistant
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-windows.txt
```

### 3. Install Node.js

Download from [nodejs.org](https://nodejs.org/) (LTS version 22+).

Verify:
```powershell
node --version
npm --version
```

### 4. Build Frontend

```powershell
cd frontend
npm ci
npm run build
```

### 5. Camera Setup

**USB Webcam (Recommended on Windows)**:
- Copy `config/examples/windows-usb-webcam.py` to `config/camera.py`
- Ensure Windows Camera Privacy is enabled:
  - Settings → Privacy & security → Camera
  - Enable "Let apps access your camera"
  - Enable "Let desktop apps access your camera"

**OAK-D Lite (Advanced)**:
- Requires USB 3.x connection
- Install DepthAI: `pip install depthai`
- Limited Windows support; prefer Linux/macOS

### 6. Run SINA

**Quick start**:
```powershell
python run_sina_notch.py
```

**Manual start**:
```powershell
# Terminal 1 - Python backend
python main.py --telemetry-port 8765

# Terminal 2 - Electron frontend
cd frontend
npm run electron:dev
```

## Troubleshooting

### Camera Not Detected

1. Check Windows Camera Privacy settings
2. Close other apps using the camera (Teams, Zoom, etc.)
3. Run camera diagnostics:
   ```powershell
   python -c "import cv2; [print(i, cv2.VideoCapture(i).isOpened()) for i in range(5)]"
   ```

### Permission Denied

SINA captures with Python/OpenCV, not Chromium, so no permission popup appears.
Open Settings → Privacy & security → Camera and ensure all three switches are ON:

- "Camera access"
- "Let apps access your camera"
- "Let desktop apps access your camera"

The HUD's **Camera settings** button opens that page directly. After enabling
them, click **Retry** — the running engine reopens the camera without a restart.

### Low FPS

- Close background apps
- Use camera diagnostics: `python scripts/benchmark_usb_camera.py`
- Lower resolution in `config/camera.py`

## Hardware Specifications

**Minimum**:
- Intel i5-8250U or equivalent
- 8GB RAM
- USB 2.0 webcam

**Recommended**:
- Intel i7 or AMD Ryzen 7
- 16GB RAM
- USB 3.0 webcam or OAK-D Lite

## Next Steps

- [Camera Setup Guide](camera-setup.md)
- [Troubleshooting Guide](troubleshooting.md)