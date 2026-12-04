"""
config/examples/windows-usb-webcam.py

Example configuration for Windows with USB webcam.
Copy to config/camera.py to use.
"""
from enum import Enum

class CameraMode(Enum):
    AUTO = "AUTO"
    OAK_ONLY = "OAK_ONLY"
    USB_ONLY = "USB_ONLY"

# Use USB webcam on Windows (OAK-D not fully supported on Windows)
CAMERA_MODE = CameraMode.USB_ONLY
USB_DEVICE_INDEX = 0  # First webcam

# RGB Camera Settings
RGB_WIDTH = 640
RGB_HEIGHT = 400
RGB_FPS = 15

# Stereo hardware disabled (USB webcam has no depth)
ENABLE_STEREO_HARDWARE = False

# Queue Settings
QUEUE_SIZE = 4
BLOCKING_QUEUE = False