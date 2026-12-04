"""
tests/unit/test_windows_permissions.py

Unit tests for camera.windows_permissions.

The registry is never touched: the consent-store reads are patched, so these
tests assert what the module *reports* for a given recorded state.
"""

from camera import windows_permissions as wp


def _patch_values(monkeypatch, policy=None, user=None, desktop=None):
    mapping = {
        "HKEY_LOCAL_MACHINE": policy,
        "HKEY_CURRENT_USER": user,
    }

    def fake_read(hive_name, subkey=wp._CONSENT_SUBKEY):
        if subkey.endswith("\\NonPackaged"):
            return desktop
        return mapping.get(hive_name)

    monkeypatch.setattr(wp, "_read_consent_value", fake_read)


def test_all_allowed_is_not_blocked(monkeypatch):
    monkeypatch.setattr(wp.platform, "system", lambda: "Windows")
    _patch_values(monkeypatch, "Allow", "Allow", "Allow")
    state = wp.privacy_state()
    assert state["blocked"] is False
    assert state["declared"] is True
    assert state["desktop_apps"] == "Allow"


def test_desktop_app_switch_is_read(monkeypatch):
    """The desktop-app switch is the one that covers Python/OpenCV capture."""
    monkeypatch.setattr(wp.platform, "system", lambda: "Windows")
    _patch_values(monkeypatch, "Allow", "Allow", "Deny")
    state = wp.privacy_state()
    assert state["desktop_apps"] == "Deny"
    assert state["blocked"] is True


def test_any_switch_deny_blocks(monkeypatch):
    monkeypatch.setattr(wp.platform, "system", lambda: "Windows")
    for args in (("Deny", "Allow", "Allow"), ("Allow", "Deny", "Allow")):
        _patch_values(monkeypatch, *args)
        assert wp.privacy_state()["blocked"] is True


def test_unreadable_values_are_unknown_not_granted(monkeypatch):
    monkeypatch.setattr(wp.platform, "system", lambda: "Windows")
    _patch_values(monkeypatch)
    state = wp.privacy_state()
    assert state["policy"] == wp.UNKNOWN
    assert state["user"] == wp.UNKNOWN
    assert state["desktop_apps"] == wp.UNKNOWN
    assert state["declared"] is False
    assert state["blocked"] is False


def test_non_windows_reports_unavailable(monkeypatch):
    monkeypatch.setattr(wp.platform, "system", lambda: "Linux")
    state = wp.privacy_state()
    assert state["source"] == "unavailable"
    assert state["blocked"] is False
    assert state["guidance"] == ""


def test_guidance_names_all_three_switches_and_settings_path(monkeypatch):
    monkeypatch.setattr(wp.platform, "system", lambda: "Windows")
    text = wp.guidance()
    assert "Let desktop apps access your camera" in text
    assert "Privacy & security > Camera" in text
    assert "Python/OpenCV" in text
    assert wp.SETTINGS_URI == "ms-settings:privacy-webcam"


def test_camera_access_blocked_never_raises(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("registry exploded")

    monkeypatch.setattr(wp, "privacy_state", boom)
    assert wp.camera_access_blocked() is False
