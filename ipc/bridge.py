"""
ipc/bridge.py

Camera IPC Bridge — HTTP REST + WebSocket server on 127.0.0.1:8766.

Exposes the CameraSubsystem over localhost-only REST and WebSocket channels
for the Electron+React HUD. Runs in a background thread of the Python engine.

Deliberately standard-library only (http.server + a minimal RFC 6455 server),
for the same reason app/telemetry_bridge.py is: the bundled runtime installs
only numpy, opencv-python and pyttsx3. A third-party web framework here would
make the bridge unimportable in the packaged application.

REST Endpoints (application/json):
  POST /camera/start       — Start camera subsystem
  POST /camera/stop        — Stop camera subsystem
  POST /camera/reset       — Reset camera (stop + rediscover + start)
  POST /camera/select      — Select device_index (body: {"device_index": 0})
  POST /camera/mode        — Set CameraMode (body: {"mode": "AUTO|OAK_ONLY|USB_ONLY"})
  GET  /status             — Full camera status (JSON)
  GET  /health             — Liveness check (always 200 OK)

WebSocket Channels:
  /ws/frames               — JPEG frames @ adaptive quality (60-95)
  /ws/detections           — Detection events (JSON)
  /ws/status               — Status updates (JSON)

Security:
  - Binds 127.0.0.1 ONLY (refused at construction for any other host)
  - Rejects requests whose Host header is not a loopback name (DNS rebinding)
  - Rejects browser WebSocket handshakes from a non-local Origin
  - Request bodies are size-limited and schema-validated
  - No authentication (localhost trust boundary); no command execution, no
    filesystem paths and no credentials are ever returned

Status honesty:
  - A watcher thread pushes the subsystem's real status (including retry
    counts, error codes and device inventory) on change, plus a heartbeat.
  - Frames are published only while the camera is CONNECTED and the frame is
    fresh (camera.latest_frame), so the HUD never shows a frozen scene.

Port 8766 is chosen to avoid conflict with the telemetry bridge (8765). If the
port is already in use the bridge reports it instead of crashing the engine.
"""

import base64
import hashlib
import json
import logging
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urlsplit

import numpy as np

from camera.subsystem import CameraSubsystem
from config.camera import CameraMode

logger = logging.getLogger(__name__)

# Server configuration
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
ALLOWED_ORIGINS = [
    "http://localhost:8080",
    "http://localhost:3000",
    "http://localhost:5173",
    "http://127.0.0.1:8080",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
]
# A packaged renderer loads from file://, which browsers present as "null" or
# "file://". Those are the app itself, not a foreign website.
LOCAL_FILE_ORIGINS = {"null", "file://"}

# Frame streaming
JPEG_QUALITY_HIGH = 85
JPEG_QUALITY_LOW = 60
FRAME_LAG_THRESHOLD_MS = 100.0
FRAME_MAX_AGE_S = 1.0
FRAME_PUBLISH_INTERVAL_S = 0.1

# Status publishing
STATUS_POLL_INTERVAL_S = 0.25
STATUS_HEARTBEAT_S = 5.0

# Limits
MAX_BODY_BYTES = 64 * 1024
MAX_WS_FRAME_BYTES = 256 * 1024
WS_SOCKET_TIMEOUT_S = 1.0

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _is_loopback_origin(origin: str) -> bool:
    """True for http(s) origins whose host is a loopback name."""
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1")


def origin_allowed(origin: Optional[str]) -> bool:
    """
    True when a WebSocket handshake Origin may talk to this bridge.

    A missing Origin means a non-browser client on this machine. Packaged
    Electron (file://) arrives as "null"/"file://". A development renderer may
    run on any loopback port (Vite picks 5173, or the next free port), so every
    loopback http(s) origin is accepted. Foreign websites are not.
    """
    if not origin:
        return True
    if origin in LOCAL_FILE_ORIGINS:
        return True
    return _is_loopback_origin(origin)


def host_allowed(host_header: Optional[str]) -> bool:
    """True only for loopback Host headers (blocks DNS rebinding)."""
    if not host_header:
        return True
    hostname = host_header
    if hostname.startswith("["):
        end = hostname.find("]")
        if end != -1:
            hostname = hostname[: end + 1]
    elif ":" in hostname:
        hostname = hostname.rsplit(":", 1)[0]
    return hostname in LOOPBACK_HOSTS


# ---------------------------------------------------------------------------
# Minimal RFC 6455 server side (send text/binary, receive control frames)
# ---------------------------------------------------------------------------

def _recv_exact(sock: socket.socket, count: int) -> bytes:
    buffer = b""
    while len(buffer) < count:
        chunk = sock.recv(count - len(buffer))
        if not chunk:
            raise ConnectionError("websocket closed")
        buffer += chunk
    return buffer


def _read_client_frame(sock: socket.socket):
    header = _recv_exact(sock, 2)
    opcode = header[0] & 0x0F
    masked = bool(header[1] & 0x80)
    length = header[1] & 0x7F
    if length == 126:
        length = struct.unpack(">H", _recv_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack(">Q", _recv_exact(sock, 8))[0]
    if length > MAX_WS_FRAME_BYTES:
        raise ConnectionError("websocket frame too large")
    mask = _recv_exact(sock, 4) if masked else b"\x00\x00\x00\x00"
    payload = bytearray(_recv_exact(sock, length)) if length else bytearray()
    if masked:
        for index in range(length):
            payload[index] ^= mask[index % 4]
    return opcode, bytes(payload)


class _WebSocket:
    """One accepted WebSocket client. Sends are serialized per connection."""

    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._lock = threading.Lock()
        self.alive = True

    def _frame(self, opcode: int, payload: bytes) -> None:
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(length)
        elif length < 65536:
            header.append(126)
            header += struct.pack(">H", length)
        else:
            header.append(127)
            header += struct.pack(">Q", length)
        with self._lock:
            if not self.alive:
                raise OSError("websocket closed")
            self._sock.sendall(bytes(header) + payload)

    def send_text(self, text: str) -> None:
        self._frame(0x1, text.encode("utf-8"))

    def send_json(self, payload: Dict[str, Any]) -> None:
        self.send_text(json.dumps(payload, default=str))

    def send_bytes(self, payload: bytes) -> None:
        self._frame(0x2, payload)

    def pong(self, payload: bytes) -> None:
        self._frame(0xA, payload)

    def close(self) -> None:
        if self.alive:
            try:
                self._frame(0x8, b"")
            except Exception:  # pragma: no cover - best effort
                pass
        self.alive = False
        try:
            self._sock.close()
        except Exception:  # pragma: no cover
            pass


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------

class _BridgeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, bridge: "CameraBridge") -> None:
        self.bridge = bridge
        super().__init__(address, handler)


class _BridgeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "SinaCameraBridge/1.0"

    # -- quiet access log: one line per request is noise for an internal HUD
    def log_message(self, fmt, *args):  # noqa: A003 - stdlib signature
        logger.debug("[CameraBridge] %s", fmt % args)

    # -- helpers ---------------------------------------------------------

    @property
    def bridge(self) -> "CameraBridge":
        return self.server.bridge  # type: ignore[attr-defined]

    def _cors_headers(self) -> None:
        origin = self.headers.get("Origin", "")
        if origin and origin_allowed(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length > MAX_BODY_BYTES:
            raise ValueError("request body too large")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"invalid JSON body: {exc}") from exc
        if not isinstance(body, dict):
            raise ValueError("body must be a JSON object")
        return body

    def _host_ok(self) -> bool:
        if host_allowed(self.headers.get("Host")):
            return True
        logger.warning(
            "[CameraBridge] rejected request with Host=%r", self.headers.get("Host")
        )
        self._send_json({"success": False, "error": "forbidden host"}, status=403)
        return False

    # -- verbs -----------------------------------------------------------

    def do_OPTIONS(self) -> None:  # noqa: N802 - stdlib signature
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self._cors_headers()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        if not self._host_ok():
            return
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._send_json(
                {"status": "ok", "bridge": "camera", "port": self.bridge.port}
            )
        elif path == "/status":
            self._send_json(self.bridge.status_payload())
        elif path in ("/ws/frames", "/ws/status", "/ws/detections"):
            self._handle_websocket(path)
        else:
            self._send_json({"error": "not found"}, status=404)

    def do_POST(self) -> None:  # noqa: N802
        if not self._host_ok():
            return
        path = self.path.split("?", 1)[0]
        camera = self.bridge.camera

        if camera is None:
            self._send_json(
                {
                    "success": False,
                    "error": "this run has no live camera (synthetic source)",
                },
                status=409,
            )
            return

        try:
            body = self._read_json_body()
        except ValueError as exc:
            self._send_json({"success": False, "error": str(exc)}, status=400)
            return

        try:
            if path == "/camera/start":
                camera.start()
                self._send_json({"success": True, "status": camera.get_status()})
            elif path == "/camera/stop":
                camera.stop()
                self._send_json({"success": True, "status": camera.get_status()})
            elif path == "/camera/reset":
                camera.reset()
                self._send_json({"success": True, **self.bridge.status_payload()})
            elif path == "/camera/select":
                index = body.get("device_index")
                if isinstance(index, bool) or not isinstance(index, int):
                    self._send_json(
                        {"success": False, "error": "device_index must be an integer 0-9"},
                        status=400,
                    )
                    return
                if not 0 <= index <= 9:
                    self._send_json(
                        {"success": False, "error": "device_index must be 0-9"},
                        status=400,
                    )
                    return
                camera.reconfigure(None, index)
                self._send_json({"success": True, **self.bridge.status_payload()})
            elif path == "/camera/mode":
                raw = body.get("mode")
                if not isinstance(raw, str) or raw.upper() not in (
                    "AUTO",
                    "OAK_ONLY",
                    "USB_ONLY",
                ):
                    self._send_json(
                        {
                            "success": False,
                            "error": "mode must be AUTO, OAK_ONLY, or USB_ONLY",
                        },
                        status=400,
                    )
                    return
                camera.reconfigure(CameraMode[raw.upper()], None)
                self._send_json({"success": True, **self.bridge.status_payload()})
            else:
                self._send_json({"error": "not found"}, status=404)
        except Exception as exc:
            logger.error("[CameraBridge] %s failed: %s", path, exc)
            self._send_json({"success": False, "error": str(exc)}, status=500)

    # -- websocket -------------------------------------------------------

    def _handle_websocket(self, path: str) -> None:
        if (self.headers.get("Upgrade") or "").lower() != "websocket":
            self._send_json({"error": "expected websocket upgrade"}, status=400)
            return
        if not origin_allowed(self.headers.get("Origin")):
            logger.warning(
                "[CameraBridge] rejected WebSocket from Origin=%r",
                self.headers.get("Origin"),
            )
            self._send_json({"error": "forbidden origin"}, status=403)
            return

        key = self.headers.get("Sec-WebSocket-Key")
        if not key:
            self._send_json({"error": "missing Sec-WebSocket-Key"}, status=400)
            return
        accept = base64.b64encode(
            hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()
        ).decode("ascii")

        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.wfile.flush()

        # From here the connection is a WebSocket; never fall back to HTTP/1.1
        # request parsing on this socket.
        self.close_connection = True

        ws = _WebSocket(self.connection)
        group = self.bridge.subscriber_group(path)
        group.add(ws)
        logger.info("[CameraBridge] WebSocket %s connected", path)

        try:
            if path == "/ws/status":
                ws.send_json(self.bridge.status_payload())
            self.connection.settimeout(WS_SOCKET_TIMEOUT_S)
            while not self.bridge.stopping:
                try:
                    opcode, payload = _read_client_frame(self.connection)
                except socket.timeout:
                    continue
                if opcode == 0x8:  # close
                    break
                if opcode == 0x9:  # ping
                    ws.pong(payload)
        except Exception as exc:  # pragma: no cover - client dependent
            logger.debug("[CameraBridge] WebSocket %s ended: %s", path, exc)
        finally:
            group.discard(ws)
            ws.close()
            logger.info("[CameraBridge] WebSocket %s disconnected", path)


# ---------------------------------------------------------------------------
# Bridge
# ---------------------------------------------------------------------------

class CameraBridge:
    """
    Background HTTP + WebSocket server for the camera subsystem.

    Usage:
        bridge = CameraBridge(camera_subsystem)
        bridge.start()
        bridge.wait_ready()
        # ... run main pipeline ...
        bridge.stop()
    """

    def __init__(
        self,
        camera: Optional[CameraSubsystem],
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
    ) -> None:
        # ``camera`` is None when the run has no live camera (synthetic
        # scenarios, file playback). The bridge still runs so the HUD can learn
        # that honestly instead of concluding the engine is not reporting.
        if host != "127.0.0.1":
            raise ValueError(f"CameraBridge MUST bind 127.0.0.1 only, got {host!r}")

        self.camera = camera
        self._host = host
        self._port = port

        self._server: Optional[_BridgeHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._watch_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._ready = threading.Event()
        self._startup_error: Optional[str] = None

        self._frame_subs: Set[_WebSocket] = set()
        self._detection_subs: Set[_WebSocket] = set()
        self._status_subs: Set[_WebSocket] = set()

        self._jpeg_quality = JPEG_QUALITY_HIGH
        self._last_frame_time = 0.0

    # -- lifecycle -------------------------------------------------------

    @property
    def stopping(self) -> bool:
        return self._stop_event.is_set()

    def start(self) -> None:
        """Start the server plus the status/frame publisher thread."""
        if self._thread is not None:
            logger.warning("[CameraBridge] Already started")
            return

        self._stop_event.clear()
        self._ready.clear()
        self._startup_error = None
        self._thread = threading.Thread(
            target=self._run_server, name="CameraBridge", daemon=True
        )
        self._thread.start()
        self._watch_thread = threading.Thread(
            target=self._watch_loop, name="CameraBridge-watch", daemon=True
        )
        self._watch_thread.start()
        logger.info("[CameraBridge] Started on %s:%d", self._host, self._port)

    def wait_ready(self, timeout: float = 3.0) -> bool:
        """Block until the site is listening (or failed to bind)."""
        self._ready.wait(timeout=timeout)
        return self._startup_error is None

    @property
    def startup_error(self) -> Optional[str]:
        return self._startup_error

    def stop(self) -> None:
        if self._thread is None:
            return
        logger.info("[CameraBridge] Stopping")
        self._stop_event.set()

        server = self._server
        if server is not None:
            try:
                server.shutdown()
            except Exception:  # pragma: no cover
                pass
            try:
                server.server_close()
            except Exception:  # pragma: no cover
                pass
        self._server = None

        thread = self._thread
        thread.join(timeout=5.0)
        self._thread = None

        watch = self._watch_thread
        if watch is not None:
            watch.join(timeout=2.0)
            self._watch_thread = None
        logger.info("[CameraBridge] Stopped")

    @property
    def url(self) -> str:
        return f"http://{self._host}:{self._port}"

    @property
    def port(self) -> int:
        return self._port

    # -- internals -------------------------------------------------------

    def _run_server(self) -> None:
        try:
            self._server = _BridgeHTTPServer(
                (self._host, self._port), _BridgeHandler, self
            )
        except OSError as exc:
            self._startup_error = (
                f"camera bridge could not bind {self._host}:{self._port}: {exc}"
            )
            logger.error("[CameraBridge] %s", self._startup_error)
            self._ready.set()
            return

        self._ready.set()
        try:
            self._server.serve_forever(poll_interval=0.2)
        except Exception as exc:  # pragma: no cover
            logger.error("[CameraBridge] Server thread crashed: %s", exc, exc_info=True)

    def subscriber_group(self, path: str) -> Set[_WebSocket]:
        if path == "/ws/frames":
            return self._frame_subs
        if path == "/ws/detections":
            return self._detection_subs
        return self._status_subs

    def status_payload(self) -> Dict[str, Any]:
        if self.camera is None:
            # No camera in this run: report SIMULATED so the HUD shows a blue
            # "Simulated" badge instead of a false "Camera offline" alarm.
            return {
                "status": "SIMULATED",
                "backend": "none",
                "mode": "SIMULATED",
                "device_index": None,
                "depth_status": "DEPTH_DISABLED",
                "retry_count": 0,
                "last_error": None,
                "error_code": None,
                "error_hint": None,
                "fps_capture": None,
                "available_devices": [],
                "last_frame_age_s": None,
                "bridge": "connected",
                "bridge_port": self._port,
                "updated_at": time.time(),
            }
        try:
            payload = dict(self.camera.get_status_detail())
        except Exception as exc:  # pragma: no cover - defensive
            return {"status": "ERROR", "last_error": str(exc), "backend": "none"}
        payload["bridge"] = "connected"
        payload["bridge_port"] = self._port
        payload["updated_at"] = time.time()
        return payload

    # -- publisher -------------------------------------------------------

    def _watch_loop(self) -> None:
        """
        Push the subsystem's real state to subscribers.

        Status is sent when it changes and as a heartbeat when it does not.
        Frames are sent only while the camera is connected and the frame is
        fresh, so a stalled camera goes quiet instead of freezing the HUD.
        """
        last_status: Optional[Dict[str, Any]] = None
        last_heartbeat = 0.0
        last_frame_publish = 0.0

        while not self._stop_event.is_set():
            try:
                now = time.monotonic()
                if self._status_subs:
                    status = self.status_payload()
                    if (
                        status != last_status
                        or (now - last_heartbeat) >= STATUS_HEARTBEAT_S
                    ):
                        self.publish_status(status)
                        last_status = status
                        last_heartbeat = now
                else:
                    last_status = None

                if (
                    self._frame_subs
                    and self.camera is not None
                    and (now - last_frame_publish) >= FRAME_PUBLISH_INTERVAL_S
                ):
                    frame = self.camera.latest_frame(max_age_s=FRAME_MAX_AGE_S)
                    if frame is not None:
                        self.publish_frame(frame)
                        last_frame_publish = now
            except Exception as exc:  # pragma: no cover - defensive
                logger.debug("[CameraBridge] watch loop error: %s", exc)

            self._stop_event.wait(STATUS_POLL_INTERVAL_S)

    def _broadcast(self, group: Set[_WebSocket], send) -> List[_WebSocket]:
        dead: List[_WebSocket] = []
        for ws in list(group):
            try:
                send(ws)
            except Exception:  # pragma: no cover - client dependent
                dead.append(ws)
        for ws in dead:
            group.discard(ws)
        return dead

    def publish_frame(self, frame: np.ndarray) -> None:
        """Publish a BGR frame as JPEG to /ws/frames subscribers."""
        if not self._frame_subs:
            return
        try:
            import cv2  # noqa: PLC0415

            ok, buffer = cv2.imencode(
                ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self._jpeg_quality]
            )
            if not ok:
                return
            jpeg_bytes = buffer.tobytes()

            now = time.monotonic()
            lag_ms = (
                (now - self._last_frame_time) * 1000.0
                if self._last_frame_time > 0
                else 0.0
            )
            self._last_frame_time = now
            if lag_ms > FRAME_LAG_THRESHOLD_MS and self._jpeg_quality > JPEG_QUALITY_LOW:
                self._jpeg_quality = JPEG_QUALITY_LOW
            elif (
                lag_ms <= FRAME_LAG_THRESHOLD_MS * 0.5
                and self._jpeg_quality < JPEG_QUALITY_HIGH
            ):
                self._jpeg_quality = JPEG_QUALITY_HIGH

            self._broadcast(self._frame_subs, lambda ws: ws.send_bytes(jpeg_bytes))
        except Exception as exc:  # pragma: no cover
            logger.debug("[CameraBridge] publish_frame failed: %s", exc)

    def publish_detection(self, detection: Dict[str, Any]) -> None:
        if not self._detection_subs:
            return
        self._broadcast(self._detection_subs, lambda ws: ws.send_json(detection))

    def publish_status(self, status: Dict[str, Any]) -> None:
        if not self._status_subs:
            return
        self._broadcast(self._status_subs, lambda ws: ws.send_json(status))
