"""
config/examples/macos-usb-webcam.py

Example configuration for macOS with USB webcam.
Copy to config/camera.py to use.
"""
from enum import Enum

class CameraMode(Enum):
    AUTO = "AUTO"
    OAK_ONLY = "OAK_ONLY"
    USB_ONLY = "USB_ONLY"

# Use USB webcam (OAK-D supported but optional on macOS)
CAMERA_MODE = CameraMode.AUTO
USB_DEVICE_INDEX = 0

# RGB Camera Settings
RGB_WIDTH = 640
RGB_HEIGHT = 400
RGB_FPS = 15

# Stereo hardware disabled for USB-only setup
ENABLE_STEREO_HARDWARE = False

# Queue Settings
QUEUE_SIZE = 4
BLOCKING_QUEUE = False