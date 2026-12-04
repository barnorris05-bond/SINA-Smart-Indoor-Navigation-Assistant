"""
config/examples/linux-oak-d.py

Example configuration for Linux with OAK-D Lite.
Copy to config/camera.py to use.
"""
from enum import Enum

class CameraMode(Enum):
    AUTO = "AUTO"
    OAK_ONLY = "OAK_ONLY"
    USB_ONLY = "USB_ONLY"

# Prefer OAK-D Lite, fall back to USB if unavailable
CAMERA_MODE = CameraMode.AUTO
USB_DEVICE_INDEX = 0

# RGB Camera Settings (OAK-D Lite)
RGB_WIDTH = 640
RGB_HEIGHT = 400
RGB_FPS = 15

# Stereo depth enabled (requires USB 3.x connection)
ENABLE_STEREO_HARDWARE = True

# Mono Cameras (stereo pair)
MONO_WIDTH = 640
MONO_HEIGHT = 480
DEPTH_FPS = 15

# Stereo Settings
ENABLE_LEFT_RIGHT_CHECK = True

def get_stereo_preset():
    import depthai as dai
    return dai.node.StereoDepth.PresetMode.FAST_DENSITY

def get_stereo_align_socket():
    import depthai as dai
    return dai.CameraBoardSocket.CAM_A

STEREO_CONFIDENCE_THRESHOLD = 200
DEPTH_MIN_MM = 200
DEPTH_MAX_MM = 20000
DEPTH_MIN_VALID_RATIO = 0.2
DEPTH_MIN_SAMPLES = 30
DEPTH_WARMUP_FRAMES = 20

# Queue Settings
QUEUE_SIZE = 4
BLOCKING_QUEUE = False