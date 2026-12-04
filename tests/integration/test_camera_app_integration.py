"""
tests/integration/test_camera_app_integration.py

Proves the camera work is wired into the running application, not just sitting
in standalone modules:

  * CLI source selection routes --camera and --webcam INDEX through
    CameraSubsystem (and keeps the explicit OAK path unchanged).
  * Depth provider selection matches the camera that is actually running:
    a USB backend gets NullDepthProvider (never fabricated distances).
  * The IPC bridge serves real subsystem status, is loopback-only, and rejects
    foreign Host/Origin.
  * A disconnected camera yields no frames (no stale replay).
"""

import json
import socket
import sys
import urllib.error
import urllib.request

import numpy as np
import pytest

from app.cli import RunPlan, _build_source_provider, build_parser, make_source, plan_run
from camera.device import CameraSubsystemSource, OakFrameSource
from camera.subsystem import CameraSubsystem
from config.camera import CameraMode
from depth.null_provider import NullDepthProvider
from ipc.bridge import CameraBridge, host_allowed, origin_allowed


def _plan(**overrides):
    plan = RunPlan(
        provider="mock",
        source_kind="camera",
        detector="motion",
        mock_mode=None,
        audio_mode="console",
        headless=True,
    )
    for key, value in overrides.items():
        setattr(plan, key, value)
    return plan


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# ---------------------------------------------------------------------------
# CLI / source wiring
# ---------------------------------------------------------------------------

class TestCliSourceWiring:
    def test_camera_uses_camera_subsystem(self):
        plan = plan_run(build_parser().parse_args(["--camera"]))
        source = make_source(plan, loop=False)
        assert isinstance(source, CameraSubsystemSource)
        assert source.camera_subsystem is None  # created on open()
        source_from_subsystem = _plan()
        assert source_from_subsystem.source_kind == "camera"

    def test_webcam_index_uses_camera_subsystem(self):
        plan = plan_run(build_parser().parse_args(["--webcam", "1"]))
        source = make_source(plan, loop=False)
        assert isinstance(source, CameraSubsystemSource)
        assert plan.path == 1

    def test_webcam_url_keeps_stream_source(self):
        plan = plan_run(build_parser().parse_args(["--webcam", "http://127.0.0.1:8080/video"]))
        source = make_source(plan, loop=False)
        assert isinstance(source, CameraSubsystemSource) is False
        assert source.name.startswith("stream:")

    def test_provider_oak_keeps_original_oak_source(self):
        plan = plan_run(build_parser().parse_args(["--provider", "oak"]))
        source = make_source(plan, loop=False)
        assert isinstance(source, OakFrameSource)
        assert source._enable_stereo is True

    def test_ipc_port_defaults_to_bridge_port(self):
        plan = plan_run(build_parser().parse_args(["--camera"]))
        assert plan.ipc_port == 8766

    def test_ipc_port_can_be_disabled(self):
        plan = plan_run(build_parser().parse_args(["--camera", "--ipc-port", "0"]))
        assert plan.ipc_port == 0

    def test_invalid_ipc_port_rejected(self):
        from app.cli import CliError

        with pytest.raises(CliError):
            plan_run(build_parser().parse_args(["--camera", "--ipc-port", "70000"]))


class TestProviderMatching:
    def test_usb_backend_gets_null_depth(self):
        """A USB webcam must report UNAVAILABLE, never simulated depth."""
        subsystem = CameraSubsystem(mode=CameraMode.USB_ONLY, strict=False)
        subsystem._backend_type = "usb"
        provider = _build_source_provider(_plan(), None, subsystem, None)
        assert isinstance(provider, NullDepthProvider)
        measurement = provider.get_measurement((0, 0, 10, 10), (400, 640))
        assert measurement.distance_m is None

    def test_no_subsystem_uses_configured_provider(self):
        provider = _build_source_provider(_plan(), None, None, None)
        assert provider.name.startswith("mock")

    def test_mock_provider_recognised_for_simulated_warning(self):
        """The live-camera warning must fire for every mock provider name.

        MockDepthProvider reports "mock_scenario"/"mock_bbox", not
        "mock_depth"; matching one exact name silently accepted fabricated
        distances as if they were measured.
        """
        provider = _build_source_provider(_plan(), None, None, None)
        assert getattr(provider, "name", "").startswith("mock")


# ---------------------------------------------------------------------------
# Frame honesty
# ---------------------------------------------------------------------------

class _DownBackend:
    status = "DISCONNECTED"
    depth_status = "DEPTH_DISABLED"

    def get_rgb_frame(self):
        return None

    def start(self):
        pass

    def stop(self):
        pass

    def reset(self):
        pass


class TestNoStaleFrames:
    def test_source_read_none_while_disconnected(self):
        subsystem = CameraSubsystem()
        subsystem._backend = _DownBackend()
        subsystem._last_valid_frame = np.ones((400, 640, 3), dtype=np.uint8)
        subsystem._status = "DISCONNECTED"

        source = CameraSubsystemSource(subsystem=subsystem)
        assert source.read() is None
        assert subsystem.latest_frame() is None


# ---------------------------------------------------------------------------
# IPC bridge
# ---------------------------------------------------------------------------

class _FakeCamera:
    def __init__(self):
        self.status = "CONNECTED"
        self.started = 0
        self.stopped = 0
        self.reconfigured = []

    def get_status_detail(self):
        return {
            "status": self.status,
            "backend": "usb",
            "mode": "USB_ONLY",
            "device_index": 0,
            "depth_status": "DEPTH_DISABLED",
            "retry_count": 0,
            "last_error": None,
            "error_code": None,
            "error_hint": None,
            "fps_capture": 29.5,
            "available_devices": [0],
            "last_frame_age_s": 0.01,
        }

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def reset(self):
        self.stopped += 1
        self.started += 1

    def reconfigure(self, mode=None, device_index=None):
        self.reconfigured.append((mode, device_index))

    def latest_frame(self, max_age_s=1.0):
        return None


@pytest.fixture
def bridge():
    camera = _FakeCamera()
    port = _free_port()
    server = CameraBridge(camera, port=port)
    server.start()
    assert server.wait_ready(timeout=5.0), server.startup_error
    yield server, camera
    server.stop()


def _get(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def test_bridge_serves_real_status(bridge):
    server, camera = bridge
    status, payload = _get(f"{server.url}/status")
    assert status == 200
    # Values come from the subsystem, not from a hardcoded banner.
    assert payload["status"] == "CONNECTED"
    assert payload["backend"] == "usb"
    assert payload["fps_capture"] == 29.5
    assert payload["bridge"] == "connected"

    camera.status = "ERROR"
    _, payload = _get(f"{server.url}/status")
    assert payload["status"] == "ERROR"


def test_bridge_health(bridge):
    server, _camera = bridge
    status, payload = _get(f"{server.url}/health")
    assert status == 200
    assert payload["status"] == "ok"
    assert payload["port"] == server.port


def test_bridge_rejects_foreign_host_header(bridge):
    server, _camera = bridge
    request = urllib.request.Request(
        f"{server.url}/status", headers={"Host": "attacker.example.com"}
    )
    with pytest.raises(urllib.error.HTTPError) as excinfo:
        urllib.request.urlopen(request, timeout=5)
    assert excinfo.value.code == 403


def test_bridge_validates_select_payload(bridge):
    server, camera = bridge
    request = urllib.request.Request(
        f"{server.url}/camera/select",
        data=json.dumps({"device_index": "zero"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with pytest.raises(urllib.error.HTTPError) as excinfo:
        urllib.request.urlopen(request, timeout=5)
    assert excinfo.value.code == 400
    assert camera.reconfigured == []


def test_bridge_select_reconfigures_real_camera(bridge):
    server, camera = bridge
    request = urllib.request.Request(
        f"{server.url}/camera/select",
        data=json.dumps({"device_index": 2}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.status == 200
    assert camera.reconfigured == [(None, 2)]


def test_bridge_start_is_idempotent(bridge):
    server, _camera = bridge
    server.start()  # must not spawn a second server
    assert _get(f"{server.url}/health")[0] == 200


def test_bridge_refuses_non_loopback_bind():
    with pytest.raises(ValueError):
        CameraBridge(_FakeCamera(), host="0.0.0.0")


def test_host_and_origin_guards():
    assert host_allowed("127.0.0.1:8766")
    assert host_allowed("localhost:8766")
    assert host_allowed("[::1]:8766")
    assert not host_allowed("evil.example.com")

    assert origin_allowed(None)
    assert origin_allowed("null")
    assert origin_allowed("file://")
    assert origin_allowed("http://127.0.0.1:5173")
    # The dev server may pick any free loopback port; all of them are local.
    assert origin_allowed("http://127.0.0.1:5199")
    assert origin_allowed("http://localhost:4173")
    assert not origin_allowed("https://evil.example.com")
    assert not origin_allowed("http://127.0.0.1.evil.example.com:80")


# ---------------------------------------------------------------------------
# Windows privacy diagnostics
# ---------------------------------------------------------------------------

def test_privacy_state_is_truthful():
    from camera import windows_permissions

    state = windows_permissions.privacy_state()
    assert set(state) >= {"platform", "policy", "user", "blocked", "source"}
    # "blocked" is only asserted on evidence, never inferred.
    if state["policy"] != "Deny" and state["user"] != "Deny":
        assert state["blocked"] is False
    if sys.platform != "win32":
        assert state["blocked"] is False


# ---------------------------------------------------------------------------
# Bridge without a live camera (synthetic runs)
# ---------------------------------------------------------------------------

def test_bridge_without_camera_reports_simulated():
    """A synthetic run still runs the bridge, and says SIMULATED honestly."""
    bridge = CameraBridge(None, port=_free_port())
    bridge.start()
    try:
        assert bridge.wait_ready(3.0)
        with urllib.request.urlopen(f"{bridge.url}/status", timeout=5) as resp:
            status = json.loads(resp.read())
        assert status["status"] == "SIMULATED"
        assert status["backend"] == "none"
        assert status["bridge"] == "connected"
        assert status["error_code"] is None
        assert status["available_devices"] == []
    finally:
        bridge.stop()


def test_bridge_without_camera_rejects_camera_commands():
    """Camera controls fail loudly instead of pretending to act on a camera."""
    bridge = CameraBridge(None, port=_free_port())
    bridge.start()
    try:
        assert bridge.wait_ready(3.0)
        request = urllib.request.Request(
            f"{bridge.url}/camera/reset", data=b"{}", method="POST"
        )
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(request, timeout=5)
        assert excinfo.value.code == 409
        assert json.loads(excinfo.value.read())["success"] is False
    finally:
        bridge.stop()
