"""
camera/windows_permissions.py

Read-only inspection of the Windows camera privacy (consent store).

Why this module exists: SINA captures frames with Python/OpenCV (Media
Foundation / DirectShow), NOT with the Electron Chromium camera APIs. An
Electron/Chromium permission prompt therefore has no effect on capture — the
Windows camera privacy switches are what gate it. This module reports what
Windows *records* instead of guessing.

Contract:
  * ``privacy_state()`` never raises and never writes to the registry.
  * The values are reported as *declared* state. Windows enforces camera
    privacy in the camera broker (or, on managed devices, through MDM policy),
    and a value read from the consent store is not proof that a capture
    attempt will be refused. It is evidence, not a verdict: the camera layer
    only reports PERMISSION_DENIED when capture also failed.
  * An unreadable or missing value is reported as "Unknown", never as
    "granted": the app must not claim a permission state it cannot verify.
  * On non-Windows platforms the state is reported as unavailable/unknown.

The three switches (all read here):
  HKLM\\...\\ConsentStore\\webcam\\Value
      "Camera access" (machine-wide)
  HKCU\\...\\ConsentStore\\webcam\\Value
      "Let apps access your camera" (per user, packaged apps)
  HKCU\\...\\ConsentStore\\webcam\\NonPackaged\\Value
      "Let desktop apps access your camera" — the switch that covers SINA's
      Python/OpenCV capture. Windows 11 exposes it in Settings but does not
      guarantee that a direct registry edit is honoured, which is why the
      recorded value is never treated as proof.
"""

from __future__ import annotations

import platform
from typing import Optional

_CONSENT_SUBKEY = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion"
    r"\CapabilityAccessManager\ConsentStore\webcam"
)

UNKNOWN = "Unknown"
ALLOW = "Allow"
DENY = "Deny"

SETTINGS_URI = "ms-settings:privacy-webcam"
SETTINGS_LABEL = "Settings > Privacy & security > Camera"

_GUIDANCE_WINDOWS = (
    "Open Settings > Privacy & security > Camera and enable 'Camera access', "
    "'Let apps access your camera' and 'Let desktop apps access your camera', "
    "then retry. SINA captures with Python/OpenCV, so an Electron permission "
    "prompt does not grant capture access."
)


def _read_consent_value(hive_name: str, subkey: str = _CONSENT_SUBKEY) -> Optional[str]:
    """Return "Allow"/"Deny" from a registry hive, or None when unreadable."""
    try:
        import winreg  # noqa: PLC0415 - Windows only
    except ImportError:
        return None

    hive = getattr(winreg, hive_name, None)
    if hive is None:
        return None

    try:
        with winreg.OpenKey(hive, subkey) as key:
            value, _kind = winreg.QueryValueEx(key, "Value")
    except OSError:
        return None

    if isinstance(value, bytes):
        try:
            value = value.decode("utf-16-le", errors="ignore").strip("\x00")
        except Exception:  # pragma: no cover - defensive
            return None
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized if normalized in (ALLOW, DENY) else None


def privacy_state() -> dict:
    """
    Describe the Windows camera privacy switches.

    Returns a dict with:
      platform     : platform.system() value
      policy       : "Allow" | "Deny" | "Unknown"   (machine-wide switch)
      user         : "Allow" | "Deny" | "Unknown"   (packaged-app switch)
      desktop_apps : "Allow" | "Deny" | "Unknown"   (desktop-app switch,
                     the one that covers SINA's Python/OpenCV capture)
      blocked      : bool — True only when a switch records Deny
      declared     : bool — the values were actually readable
      source       : "registry" | "unavailable"
      settings_uri : deep link to the Windows camera privacy page
      guidance     : user-facing remediation text (Windows only)
    """
    os_name = platform.system()
    if os_name != "Windows":
        return {
            "platform": os_name,
            "policy": UNKNOWN,
            "user": UNKNOWN,
            "desktop_apps": UNKNOWN,
            "blocked": False,
            "declared": False,
            "source": "unavailable",
            "settings_uri": "",
            "guidance": "",
        }

    policy = _read_consent_value("HKEY_LOCAL_MACHINE") or UNKNOWN
    user = _read_consent_value("HKEY_CURRENT_USER") or UNKNOWN
    desktop_apps = (
        _read_consent_value("HKEY_CURRENT_USER", _CONSENT_SUBKEY + r"\NonPackaged")
        or UNKNOWN
    )
    blocked = DENY in (policy, user, desktop_apps)
    declared = UNKNOWN not in (policy, user, desktop_apps)
    return {
        "platform": os_name,
        "policy": policy,
        "user": user,
        "desktop_apps": desktop_apps,
        "blocked": blocked,
        "declared": declared,
        "source": "registry" if declared else "partial",
        "settings_uri": SETTINGS_URI,
        "guidance": _GUIDANCE_WINDOWS,
    }


def camera_access_blocked() -> bool:
    """True only when a Windows camera switch records an explicit Deny."""
    try:
        return bool(privacy_state()["blocked"])
    except Exception:  # pragma: no cover - defensive
        return False


def guidance() -> str:
    """Remediation text for camera access problems (Windows only)."""
    if platform.system() != "Windows":
        return ""
    return _GUIDANCE_WINDOWS
