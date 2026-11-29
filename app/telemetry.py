"""
app/telemetry.py

Adapter between the SINA pipeline and the optional notch-HUD telemetry
bridge (``app/telemetry_bridge.py``, switched on with ``--telemetry-port``).

Exactly one ``FrameResult`` becomes one telemetry frame, so the frontend
never sees SINA internals and the pipeline never sees the wire schema.
Nothing is served unless the user passes the flag, and the listener is
loopback-only.

Controls arrive on the bridge's HTTP thread (``POST /control``). They are
queued here and applied on the pipeline thread at the start of the next
frame, which keeps the loop single-threaded with respect to pipeline state.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

from app.pipeline import FrameResult
from app.telemetry_bridge import EXTERNAL_SOURCE_LABEL, TelemetryBridge, build_frame
from simulation.scenarios import get_scenario
from utils.logger import logger

# Depth provider -> run-level provenance shown on the HUD badge.
PROVENANCE_BY_PROVIDER = {"oak": "MEASURED", "mock": "SIMULATED", "monocular": "ESTIMATED"}
REGIONS = ("LEFT", "CENTER", "RIGHT")


def depth_coverage(provider) -> float:
    """Valid-pixel ratio of the provider's latest depth frame.

    Falls back to 1.0 when there is no frame to judge, so a provider
    without a depth image never fakes a degraded scene. A provider must
    never break telemetry, hence the broad guard.
    """
    if provider is None or not hasattr(provider, "get_frame"):
        return 1.0
    try:
        depth = provider.get_frame()
        if depth is None:
            return 1.0
        from depth.validity import validate_depth_frame

        return float(validate_depth_frame(depth)["valid_ratio"])
    except Exception:
        return 1.0


class TelemetryPublisher:
    """Owns the loopback bridge and maps frames onto its schema."""

    def __init__(
        self,
        scenario: str,
        depth_provider: str,
        port: int = 0,
        provider=None,
        audio=None,
        source=None,
        host: str = "127.0.0.1",
        source_label: Optional[str] = None,
        token: Optional[str] = None,
        allowed_origins: Optional[List[str]] = None,
    ) -> None:
        self.host = host
        if source_label is not None:
            self.scenario = EXTERNAL_SOURCE_LABEL
            self._source_label: Optional[str] = source_label
        else:
            self.scenario = scenario
            self._source_label = None
        self.depth_provider = depth_provider
        self._provider = provider
        self._audio = audio
        self._source = source
        self._lock = threading.Lock()
        self._pending: Dict[str, Any] = {}
        self.last_frame: Optional[Dict[str, Any]] = None
        self.frames_published = 0
        _initial_scenario = EXTERNAL_SOURCE_LABEL if self._source_label is not None else scenario
        self._bridge = TelemetryBridge(
            host=host,
            port=port,
            on_control=self.on_control,
            initial_controls={
                "scenario": _initial_scenario,
                "depth_provider": depth_provider,
                "audio_muted": self.audio_muted,
            },
            allowed_origins=allowed_origins,
            token=token,
        )

    # -- lifecycle ------------------------------------------------------

    def start(self) -> None:
        self._bridge.start()

    def stop(self) -> None:
        self._bridge.stop()

    @property
    def port(self) -> int:
        return self._bridge.port

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/telemetry"

    # -- controls (HTTP thread -> pipeline thread) -----------------------

    def on_control(self, patch: Dict[str, Any]) -> None:
        """Queue a validated control patch; mutating pipeline state here
        would race the frame loop, so the patch is applied in apply_pending."""
        with self._lock:
            self._pending.update(patch)

    def apply_pending(self) -> None:
        """Apply queued UI controls. Called once per frame, on the loop thread."""
        with self._lock:
            patch, self._pending = self._pending, {}
        if not patch:
            return
        if "audio_muted" in patch:
            self.set_audio_muted(bool(patch["audio_muted"]))
        if "scenario" in patch:
            self.switch_scenario(patch["scenario"])
        if "depth_provider" in patch and patch["depth_provider"] != self.depth_provider:
            logger.info(
                "Telemetry | depth provider is fixed for a run; restart with "
                f"--provider {patch['depth_provider']} to change it"
            )

    def set_audio_muted(self, muted: bool) -> None:
        """Gate future announcements; the current utterance is not cut off."""
        if self._audio is None:
            return
        self._audio.enabled = not muted

    def switch_scenario(self, name: str) -> None:
        """Swap the playing synthetic scenario (built-in scenarios only)."""
        if self.scenario == EXTERNAL_SOURCE_LABEL:
            logger.info("Telemetry | scenario switching is not available for external sources")
            return
        scenario = get_scenario(name)
        self.scenario = scenario.name
        if self._source is not None and hasattr(self._source, "switch_to"):
            self._source.switch_to(scenario)

    @property
    def audio_muted(self) -> bool:
        return bool(self._audio is not None and not self._audio.enabled)

    # -- publishing ------------------------------------------------------

    def publish(self, result: FrameResult) -> Dict[str, Any]:
        """Publish one frame; returns it (also kept as ``last_frame``)."""
        self.apply_pending()
        frame = build_frame(
            # Monotonic across a mid-run scenario switch (source.index restarts).
            seq=self.frames_published,
            scenario=self.scenario,
            depth_provider=self.depth_provider,
            provenance=PROVENANCE_BY_PROVIDER.get(self.depth_provider, "UNAVAILABLE"),
            decision=result.decision.action.name,
            reason=result.decision.reason or "",
            coverage=float(depth_coverage(self._provider)),
            audio_muted=self.audio_muted,
            obstacles=self._obstacles(result),
            alert=self._alert(result),
            source_label=self._source_label,
        )
        self.last_frame = frame
        self.frames_published += 1
        self._bridge.publish(frame)
        return frame

    @staticmethod
    def _obstacles(result: FrameResult) -> List[Dict[str, Any]]:
        obstacles: List[Dict[str, Any]] = []
        for det in result.detections:
            # Objects with no distance have nothing to say on a distance HUD.
            if det.distance is None:
                continue
            region = det.region if det.region in REGIONS else "CENTER"
            obstacles.append({
                "id": det.track_id if det.track_id is not None else 0,
                "label": det.label,
                "region": region,
                "distance_m": float(det.distance),
                "closing_mps": float(det.closing_rate_mps or 0.0),
            })
        return obstacles

    @staticmethod
    def _alert(result: FrameResult) -> Optional[str]:
        return result.announcements[-1].text if result.announcements else None
