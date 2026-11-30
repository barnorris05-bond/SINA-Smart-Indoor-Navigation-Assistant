"""Optional local telemetry bridge for the SINA notch frontend.

Pure standard library (no new dependencies, no hardware, no network beyond a
loopback listener that only exists when you ask for it).

    GET  /telemetry  Server-Sent Events: one JSON frame per ``data:`` line
    GET  /health     {"ok": true}
    POST /control    JSON patch of {scenario, depth_provider, audio_muted}

Typical use inside the pipeline::

    bridge = TelemetryBridge(port=args.telemetry_port, on_control=handle_control)
    bridge.start()
    ...
    bridge.publish(build_frame(seq=n, scenario=..., depth_provider=..., ...))
    ...
    bridge.stop()

``publish`` never blocks the pipeline: each subscriber has a bounded queue and
the oldest frame is dropped when a slow client falls behind.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

DECISIONS = ("CONTINUE", "SLOW_DOWN", "MOVE_LEFT", "MOVE_RIGHT", "STOP")
# STALE is derived by the frontend when frames stop arriving; the backend never sends it.
PROVENANCES = ("MEASURED", "SIMULATED", "ESTIMATED", "UNAVAILABLE")
REGIONS = ("LEFT", "CENTER", "RIGHT")
SCENARIOS = (
    "approaching_person",
    "corridor_clear",
    "crossing_chair",
    "mixed",
    "static_hazards",
    "__external__",
)
EXTERNAL_SOURCE_LABEL = "__external__"
DEPTH_PROVIDERS = ("mock", "oak", "monocular")

DEFAULT_ALLOWED_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8765",
    "http://127.0.0.1:8765",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "null",  # file:// origin in some electron environments if explicitly allowed
}

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}

KEEPALIVE_S = 10.0
MAX_BODY_BYTES = 4096


def build_frame(
    *,
    seq: int,
    scenario: str,
    depth_provider: str,
    provenance: str,
    decision: str,
    reason: str,
    coverage: float,
    audio_muted: bool,
    obstacles: Iterable[Dict[str, Any]] = (),
    alert: Optional[str] = None,
    ts: Optional[float] = None,
    source_label: Optional[str] = None,
    camera_provenance: Optional[str] = None,
    detector_provenance: Optional[str] = None,
    depth_provenance: Optional[str] = None,
    tracking_provenance: Optional[str] = None,
    risk_provenance: Optional[str] = None,
    fps: Optional[float] = None,
    camera_source: Optional[str] = None,
    detector_model: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate and assemble one telemetry frame (the schema the frontend expects)."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario!r}")
    if depth_provider not in DEPTH_PROVIDERS:
        raise ValueError(f"unknown depth_provider: {depth_provider!r}")
    if provenance not in PROVENANCES:
        raise ValueError(f"unknown provenance: {provenance!r}")
    if decision not in DECISIONS:
        raise ValueError(f"unknown decision: {decision!r}")

    obs: List[Dict[str, Any]] = []
    for o in obstacles:
        if o["region"] not in REGIONS:
            raise ValueError(f"unknown region: {o['region']!r}")
        item: Dict[str, Any] = {
            "id": o["id"],
            "label": str(o["label"]),
            "region": o["region"],
            "distance_m": float(o["distance_m"]),
            "closing_mps": float(o.get("closing_mps", 0.0)),
        }
        if "track_id" in o and o["track_id"] is not None:
            item["track_id"] = int(o["track_id"])
        if "bbox" in o and o["bbox"] is not None:
            item["bbox"] = [int(v) for v in o["bbox"]]
        if "ttc_s" in o and o["ttc_s"] is not None:
            item["ttc_s"] = float(o["ttc_s"])
        if "risk_level" in o and o["risk_level"] is not None:
            item["risk_level"] = str(o["risk_level"])
        if "distance_provenance" in o and o["distance_provenance"] is not None:
            item["distance_provenance"] = str(o["distance_provenance"])
        obs.append(item)

    frame: Dict[str, Any] = {
        "seq": int(seq),
        "ts": float(time.time() if ts is None else ts),
        "scenario": scenario,
        "depth_provider": depth_provider,
        "provenance": provenance,
        "decision": decision,
        "reason": str(reason),
        "coverage": max(0.0, min(1.0, float(coverage))),
        "audio_muted": bool(audio_muted),
        "obstacles": obs,
        "alert": alert or None,
    }
    if source_label is not None:
        frame["source_label"] = source_label
    if camera_provenance is not None:
        frame["camera_provenance"] = str(camera_provenance)
    if detector_provenance is not None:
        frame["detector_provenance"] = str(detector_provenance)
    if depth_provenance is not None:
        frame["depth_provenance"] = str(depth_provenance)
    if tracking_provenance is not None:
        frame["tracking_provenance"] = str(tracking_provenance)
    if risk_provenance is not None:
        frame["risk_provenance"] = str(risk_provenance)
    if fps is not None:
        frame["fps"] = round(float(fps), 1)
    if camera_source is not None:
        frame["camera_source"] = str(camera_source)
    if detector_model is not None:
        frame["detector_model"] = str(detector_model)
    return frame


def validate_control_patch(patch: Any) -> Dict[str, Any]:
    """Return a cleaned control patch or raise ValueError."""
    if not isinstance(patch, dict):
        raise ValueError("control body must be a JSON object")
    out: Dict[str, Any] = {}
    for key, value in patch.items():
        if key == "scenario":
            if value not in SCENARIOS:
                raise ValueError(f"unknown scenario: {value!r}")
        elif key == "depth_provider":
            if value not in DEPTH_PROVIDERS:
                raise ValueError(f"unknown depth_provider: {value!r}")
        elif key == "audio_muted":
            if not isinstance(value, bool):
                raise ValueError("audio_muted must be a boolean")
        else:
            raise ValueError(f"unknown control: {key!r}")
        out[key] = value
    return out


class TelemetryBridge:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        on_control: Optional[Callable[[Dict[str, Any]], None]] = None,
        initial_controls: Optional[Dict[str, Any]] = None,
        queue_size: int = 64,
        allowed_origins: Optional[Iterable[str]] = None,
        token: Optional[str] = None,
    ) -> None:
        self._host = host
        self._requested_port = port
        self._on_control = on_control
        self._queue_size = queue_size
        self._token = token or os.environ.get("SINA_BRIDGE_TOKEN")
        self._allowed_origins: Set[str] = (
            set(allowed_origins) if allowed_origins is not None else set(DEFAULT_ALLOWED_ORIGINS)
        )
        self._lock = threading.Lock()
        self._subscribers: List["queue.Queue[str]"] = []
        self._last_payload: Optional[str] = None
        self._controls: Dict[str, Any] = {
            "scenario": "approaching_person",
            "depth_provider": "mock",
            "audio_muted": False,
        }
        if initial_controls:
            self._controls.update(validate_control_patch(initial_controls))
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    # ---- lifecycle -------------------------------------------------------
    @property
    def port(self) -> int:
        if self._server is None:
            return self._requested_port
        return int(self._server.server_address[1])

    def start(self) -> None:
        if self._server is not None:
            return
        bridge = self

        class Handler(_Handler):
            owner = bridge

        server = ThreadingHTTPServer((self._host, self._requested_port), Handler)
        server.daemon_threads = True
        self._server = server
        self._thread = threading.Thread(
            target=server.serve_forever, name="sina-telemetry-bridge", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        with self._lock:
            for q in self._subscribers:
                _put_drop_oldest(q, "")  # empty string wakes and ends the stream
            self._subscribers.clear()

    # ---- pipeline-facing API ---------------------------------------------
    def publish(self, frame: Dict[str, Any]) -> None:
        payload = json.dumps(frame, separators=(",", ":"))
        with self._lock:
            self._last_payload = payload
            subs = list(self._subscribers)
        for q in subs:
            _put_drop_oldest(q, payload)

    def get_controls(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._controls)

    # ---- used by the HTTP handler ----------------------------------------
    def _subscribe(self) -> "queue.Queue[str]":
        q: "queue.Queue[str]" = queue.Queue(maxsize=self._queue_size)
        with self._lock:
            if self._last_payload is not None:
                q.put_nowait(self._last_payload)
            self._subscribers.append(q)
        return q

    def _unsubscribe(self, q: "queue.Queue[str]") -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def _apply_control(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self._controls.update(patch)
            current = dict(self._controls)
        if self._on_control is not None and patch:
            self._on_control(dict(patch))
        return current


def _put_drop_oldest(q: "queue.Queue[str]", item: str) -> None:
    while True:
        try:
            q.put_nowait(item)
            return
        except queue.Full:
            try:
                q.get_nowait()
            except queue.Empty:
                pass


class _Handler(BaseHTTPRequestHandler):
    owner: TelemetryBridge  # set by subclass in start()
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # keep the CLI quiet
        return

    def _validate_host(self) -> bool:
        host_hdr = self.headers.get("Host", "")
        # host_hdr can be "localhost:8765" or "127.0.0.1:8765" or "localhost"
        hostname = host_hdr.split(":")[0].strip()
        allowed_hosts = set(LOOPBACK_HOSTS)
        allowed_hosts.add(self.owner._host)
        if hostname not in allowed_hosts:
            self._send_error_direct(403, "forbidden: invalid host")
            return False
        return True

    def _check_auth(self) -> bool:
        if not self.owner._token:
            return True
        auth = self.headers.get("Authorization", "")
        expected = f"Bearer {self.owner._token}"
        if auth != expected:
            self._send_error_direct(401, "unauthorized: invalid or missing bearer token")
            return False
        return True

    def _cors(self) -> bool:
        """Sets CORS headers if origin is present and allowed. Returns False if origin is rejected."""
        origin = self.headers.get("Origin")
        if not origin:
            # Same-origin or non-browser client (curl, backend, python urllib)
            return True
        if origin in self.owner._allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Vary", "Origin")
            return True
        return False

    def _send_error_direct(self, status: int, message: str) -> None:
        raw = json.dumps({"error": message}).encode("utf-8")
        self.send_response(status)
        origin = self.headers.get("Origin")
        if origin and origin in self.owner._allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _json(self, status: int, body: Dict[str, Any]) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:  # CORS preflight
        if not self._validate_host():
            return
        origin = self.headers.get("Origin")
        if origin and origin not in self.owner._allowed_origins:
            self._send_error_direct(403, "forbidden: origin not allowed")
            return
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        if not self._validate_host():
            return
        origin = self.headers.get("Origin")
        if origin and origin not in self.owner._allowed_origins:
            self._send_error_direct(403, "forbidden: origin not allowed")
            return
        if self.path == "/health":
            self._json(200, {"ok": True})
        elif self.path == "/telemetry":
            if not self._check_auth():
                return
            self._stream()
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if not self._validate_host():
            return
        origin = self.headers.get("Origin")
        if origin and origin not in self.owner._allowed_origins:
            self._send_error_direct(403, "forbidden: origin not allowed")
            return
        if self.path != "/control":
            self._json(404, {"error": "not found"})
            return
        if not self._check_auth():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY_BYTES:
                raise ValueError("missing or oversized body")
            patch = validate_control_patch(json.loads(self.rfile.read(length)))
        except (ValueError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
            return
        self._json(200, self.owner._apply_control(patch))

    def _stream(self) -> None:
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        q = self.owner._subscribe()
        try:
            while True:
                try:
                    payload = q.get(timeout=KEEPALIVE_S)
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                if payload == "":  # bridge stopping
                    return
                self.wfile.write(b"data: " + payload.encode("utf-8") + b"\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.owner._unsubscribe(q)
