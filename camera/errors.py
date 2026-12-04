"""
camera/errors.py

Shared camera failure vocabulary.

The camera layer distinguishes the failure causes a user can actually act on.
Classification is evidence-based and conservative: when the evidence does not
separate two causes, the code says so (``DEVICE_UNAVAILABLE``) instead of
picking one and sending the user down the wrong path.

Codes
-----
DEVICE_NOT_FOUND        no capture device exists at the requested index
DEVICE_BUSY             the device exists but cannot be opened (held by another
                        app, or the driver refused a second handle)
PERMISSION_DENIED       Windows camera privacy records an explicit "Deny"
DRIVER_ERROR            the device opened but never produced a usable frame
UNSUPPORTED_RESOLUTION  the device could not deliver frames at any attempted
                        resolution/backend
DEVICE_UNAVAILABLE      cannot separate busy vs. permission vs. driver
CV2_MISSING             OpenCV is not installed
UNKNOWN_ERROR           anything else
"""

from __future__ import annotations

import platform

DEVICE_NOT_FOUND = "DEVICE_NOT_FOUND"
DEVICE_BUSY = "DEVICE_BUSY"
PERMISSION_DENIED = "PERMISSION_DENIED"
DRIVER_ERROR = "DRIVER_ERROR"
UNSUPPORTED_RESOLUTION = "UNSUPPORTED_RESOLUTION"
DEVICE_UNAVAILABLE = "DEVICE_UNAVAILABLE"
CV2_MISSING = "CV2_MISSING"
UNKNOWN_ERROR = "UNKNOWN_ERROR"

ALL_CODES = (
    DEVICE_NOT_FOUND,
    DEVICE_BUSY,
    PERMISSION_DENIED,
    DRIVER_ERROR,
    UNSUPPORTED_RESOLUTION,
    DEVICE_UNAVAILABLE,
    CV2_MISSING,
    UNKNOWN_ERROR,
)

_WINDOWS_SETTINGS = (
    "Settings > Privacy & security > Camera"
)


def explain(
    code: str,
    *,
    index: int = 0,
    os_name: str | None = None,
    detail: str | None = None,
) -> str:
    """One actionable sentence for a failure code, per platform."""
    os_name = os_name or platform.system()
    windows = os_name == "Windows"

    if code == PERMISSION_DENIED:
        return (
            f"Windows camera privacy is set to Deny, so camera {index} cannot be "
            f"opened. Open {_WINDOWS_SETTINGS}, enable 'Camera access' and "
            "'Let apps access your camera', then retry. SINA captures with "
            "Python/OpenCV, so an Electron permission prompt does not grant "
            "capture access."
        )
    if code == DEVICE_NOT_FOUND:
        if windows:
            return (
                f"No camera was found at index {index}. Connect a USB webcam, "
                f"then check {_WINDOWS_SETTINGS} if it is plugged in but still "
                "not listed."
            )
        return (
            f"No camera was found at index {index}. Connect a camera and check "
            "that your user can read /dev/video* (Linux: add yourself to the "
            "'video' group)."
        )
    if code == DEVICE_BUSY:
        message = (
            f"Camera {index} exists but could not be opened. Another application "
            "(video call, browser tab, OBS) may be using it; close it and retry."
        )
        if windows:
            message += (
                f" If nothing else is using it, check {_WINDOWS_SETTINGS}."
            )
        return message
    if code == UNSUPPORTED_RESOLUTION:
        return (
            f"Camera {index} opened but returned no frames at the requested "
            "resolution, and not at the fallback resolution either. Some drivers "
            "reject the requested mode; try the default mode in your camera app, "
            "then retry."
        )
    if code == DRIVER_ERROR:
        return (
            f"Camera {index} opened but frame capture failed. This points at the "
            "device driver: reinstall or update the camera driver, then retry."
        )
    if code == DEVICE_UNAVAILABLE:
        message = (
            f"Camera {index} could not be opened. It may be in use by another "
            "application, blocked by a privacy setting, or failing in its driver."
        )
        if windows:
            message += f" Check {_WINDOWS_SETTINGS} first."
        return message
    if code == CV2_MISSING:
        return (
            "OpenCV (opencv-python) is not installed, so no camera can be "
            "opened. Install it with: pip install opencv-python"
        )
    return detail or f"Camera {index} failed to start for an unknown reason."
