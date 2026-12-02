"""Offline tests for app/telemetry_bridge.py (loopback only, no hardware)."""
import json
import urllib.error
import urllib.request
from unittest.mock import MagicMock

import pytest

from app.telemetry_bridge import (
    TelemetryBridge,
    build_frame,
    validate_control_patch,
)


def _frame(**over):
    base = dict(
        seq=1, scenario="approaching_person", depth_provider="mock",
        provenance="SIMULATED", decision="STOP", reason="person 0.9 m ahead",
        coverage=0.93, audio_muted=False, alert="Stop.",
        obstacles=[{"id": 1, "label": "person", "region": "CENTER",
                    "distance_m": 0.9, "closing_mps": 0.4}],
    )
    base.update(over)
    return build_frame(**base)


@pytest.fixture()
def bridge():
    received = []
    b = TelemetryBridge(port=0, on_control=received.append)
    b.start()
    b.received = received
    yield b
    b.stop()


def _url(b, path):
    return f"http://127.0.0.1:{b.port}{path}"


def test_build_frame_shape_and_clamp():
    f = _frame(coverage=1.7)
    assert f["coverage"] == 1.0
    assert f["obstacles"][0]["region"] == "CENTER"
    assert set(f) == {"seq", "ts", "scenario", "depth_provider", "provenance",
                      "decision", "reason", "coverage", "audio_muted", "obstacles", "alert"}


@pytest.mark.parametrize("bad", [
    dict(decision="HALT"), dict(provenance="STALE"), dict(scenario="nope"),
    dict(depth_provider="lidar"),
    dict(obstacles=[{"id": 1, "label": "x", "region": "UP", "distance_m": 1}]),
])
def test_build_frame_rejects_invalid(bad):
    with pytest.raises(ValueError):
        _frame(**bad)


@pytest.mark.parametrize("overrides", [
    {"seq": -1},
    {"seq": 2**53},
    {"ts": float("nan")},
    {"coverage": float("inf")},
    {"obstacles": [{"id": 1, "label": "person", "region": "CENTER",
                    "confidence": 1.1}]},
    {"obstacles": [{"id": 1, "label": "person", "region": "CENTER",
                    "distance_m": float("nan")}]},
    {"obstacles": [{"id": 1, "label": "person", "region": "CENTER",
                    "detection_provenance": "MODEL", "bbox": [0, 0, 2]}]},
])
def test_build_frame_rejects_malformed_numeric_and_obstacle_values(overrides):
    with pytest.raises(ValueError):
        _frame(**overrides)


def test_control_validation():
    assert validate_control_patch({"audio_muted": True}) == {"audio_muted": True}
    for bad in ({"audio_muted": "yes"}, {"scenario": "x"}, {"volume": 3}, [1]):
        with pytest.raises(ValueError):
            validate_control_patch(bad)


def test_health_and_404(bridge):
    with urllib.request.urlopen(_url(bridge, "/health"), timeout=3) as r:
        assert json.loads(r.read()) == {"ok": True}
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(_url(bridge, "/nope"), timeout=3)
    assert e.value.code == 404


def test_sse_receives_published_frame_and_replays_last(bridge):
    bridge.publish(_frame(seq=7))  # cached before any client connects
    req = urllib.request.Request(_url(bridge, "/telemetry"), headers={"Origin": "http://localhost:5173"})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert r.headers["Content-Type"] == "text/event-stream"
        assert r.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
        first = r.readline().decode()
        assert first.startswith("data: ")
        assert json.loads(first[6:])["seq"] == 7
        r.readline()  # blank separator
        bridge.publish(_frame(seq=8, decision="CONTINUE", alert=None))
        second = r.readline().decode()
        assert json.loads(second[6:])["seq"] == 8


def test_cors_rejects_unlisted_origin(bridge):
    req = urllib.request.Request(_url(bridge, "/health"), headers={"Origin": "http://evil-attacker.com"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(req, timeout=3)
    assert exc.value.code == 403


def test_host_header_validation_blocks_dns_rebinding(bridge):
    req = urllib.request.Request(_url(bridge, "/health"), headers={"Host": "attacker.com"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(req, timeout=3)
    assert exc.value.code == 403


def test_token_auth_protection():
    b = TelemetryBridge(port=0, token="secret123")
    b.start()
    try:
        # Without token -> 401
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(_url(b, "/telemetry"), timeout=3)
        assert exc.value.code == 401

        # With wrong token -> 401
        req_wrong = urllib.request.Request(_url(b, "/telemetry"), headers={"Authorization": "Bearer wrong"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req_wrong, timeout=3)
        assert exc.value.code == 401

        # With correct token -> 200
        req_ok = urllib.request.Request(_url(b, "/telemetry"), headers={"Authorization": "Bearer secret123"})
        with urllib.request.urlopen(req_ok, timeout=3) as r:
            assert r.headers["Content-Type"] == "text/event-stream"
    finally:
        b.stop()


def test_publish_with_no_clients_does_not_block(bridge):
    for i in range(500):
        bridge.publish(_frame(seq=i))


def test_slow_subscriber_drops_oldest():
    b = TelemetryBridge(port=0, queue_size=3)
    q = b._subscribe()
    for i in range(10):
        b.publish(_frame(seq=i))
    seqs = []
    while not q.empty():
        seqs.append(json.loads(q.get_nowait())["seq"])
    assert seqs == [7, 8, 9]


def _post(b, body, raw=False):
    data = body if raw else json.dumps(body).encode()
    req = urllib.request.Request(_url(b, "/control"), data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=3)


def test_control_post_updates_state_and_callback(bridge):
    with _post(bridge, {"scenario": "mixed", "audio_muted": True}) as r:
        body = json.loads(r.read())
    assert body["scenario"] == "mixed" and body["audio_muted"] is True
    assert bridge.get_controls() == body
    assert bridge.received == [{"scenario": "mixed", "audio_muted": True}]


@pytest.mark.parametrize("payload", [{"scenario": "bad"}, {"audio_muted": 1}])
def test_control_post_rejects_bad_input(bridge, payload):
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(bridge, payload)
    assert e.value.code == 400
    assert bridge.received == []


def test_control_post_rejects_malformed_json(bridge):
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(bridge, b"{not json", raw=True)
    assert e.value.code == 400


def test_cors_preflight(bridge):
    req = urllib.request.Request(_url(bridge, "/control"), method="OPTIONS", headers={"Origin": "http://localhost:5173"})
    with urllib.request.urlopen(req, timeout=3) as r:
        assert r.status == 204
        assert r.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
        assert "Content-Type" in r.headers["Access-Control-Allow-Headers"]


# ---------------------------------------------------------------------------
# Task 1 / Task 4 — external source support
# ---------------------------------------------------------------------------

def test_external_source_scenario_accepted():
    f = build_frame(
        seq=1, scenario='__external__', depth_provider='mock',
        provenance='SIMULATED', decision='CONTINUE', reason='',
        coverage=1.0, audio_muted=False,
    )
    assert f['scenario'] == '__external__'


def test_external_source_label_in_frame():
    f = build_frame(
        seq=1, scenario='__external__', depth_provider='mock',
        provenance='SIMULATED', decision='CONTINUE', reason='',
        coverage=1.0, audio_muted=False,
        source_label='my_video.mp4',
    )
    assert f['source_label'] == 'my_video.mp4'


def test_external_source_label_absent_when_not_passed():
    f = build_frame(
        seq=1, scenario='approaching_person', depth_provider='mock',
        provenance='SIMULATED', decision='CONTINUE', reason='',
        coverage=1.0, audio_muted=False,
    )
    assert 'source_label' not in f


def test_switch_scenario_noop_on_external():
    from app.telemetry import TelemetryPublisher
    mock_source = MagicMock()
    mock_source.name = 'video.mp4'
    pub = TelemetryPublisher(
        scenario='__external__',
        source_label='video.mp4',
        depth_provider='mock',
        port=0,
        source=mock_source,
    )
    pub.on_control({'scenario': 'mixed'})
    pub.apply_pending()
    mock_source.switch_to.assert_not_called()


def test_plan_run_allows_telemetry_with_video():
    import argparse
    from app.cli import plan_run, CliError
    args = argparse.Namespace(
        provider='mock',
        scenario=None,
        replay=None,
        video='foo.mp4',
        image_dir=None,
        camera=False,
        telemetry_port=8765,
        headless=True,
        visualize=False,
        no_audio=True,
        detector='auto',
        weights=None,
        mock_mode='auto',
        loop=False,
        max_frames=None,
        record=None,
        export_dir=None,
        quiet=False,
    )
    # Should not raise CliError
    plan = plan_run(args)
    assert plan.telemetry_port == 8765
    assert plan.source_kind == 'video'
