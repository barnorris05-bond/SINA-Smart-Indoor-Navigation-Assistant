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
import time
from typing import Any, Dict, List, Optional

from app.pipeline import FrameResult
from app.telemetry_bridge import EXTERNAL_SOURCE_LABEL, TelemetryBridge, build_frame
from simulation.scenarios import get_scenario
from utils.logger import logger

# Depth provider -> run-level provenance shown on the HUD badge.
PROVENANCE_BY_PROVIDER = {"oak": "MEASURED", "mock": "SIMULATED", "monocular": "ESTIMATED"}
REGIONS = ("LEFT", "CENTER", "RIGHT")

# Detector class -> short id shown on the HUD (never the Python class name).
_DETECTOR_LABELS = {
    "ONNXDetector": "onnx",
    "YOLODetector": "yolo",
    "MotionObstacleDetector": "motion",
    "TruthDetector": "truth",
    "NullDetector": "none",
}


def depth_coverage(provider) -> float:
    """Valid-pixel ratio of the provider's latest depth frame.

    No depth frame means no usable depth, so the ratio is 0.0. A fabricated
    100% would make an absent or failed depth stream look fully covered, which
    is exactly the kind of false coverage the HUD must never show. A provider
    must never break telemetry, hence the broad guard.
    """
    if provider is None or not hasattr(provider, "get_frame"):
        return 0.0
    try:
        depth = provider.get_frame()
        if depth is None:
            return 0.0
        from depth.validity import validate_depth_frame

        return float(validate_depth_frame(depth)["valid_ratio"])
    except Exception as exc:
        logger.warning(f"Telemetry | depth coverage unavailable: {exc}")
        return 0.0


def detector_label(detector) -> str:
    """Short, stable detector id for the telemetry frame."""
    if detector is None:
        return "unknown"
    name = type(detector).__name__
    label = _DETECTOR_LABELS.get(name, name)
    model_name = getattr(detector, "model_name", None)
    if label == "onnx" and model_name:
        from pathlib import Path

        return f"onnx:{Path(str(model_name)).stem}"
    return label


class TelemetryPublisher:
    """Owns the loopback bridge and maps frames onto its schema."""

    def __init__(
        self,
        scenario: str,
        depth_provider: str,
        port: int = 0,
        provider=None,
        detector=None,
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
        self._detector = detector
        self._audio = audio
        self._source = source
        self._lock = threading.Lock()
        self._pending: Dict[str, Any] = {}
        self.last_frame: Optional[Dict[str, Any]] = None
        self.frames_published = 0
        self._first_publish_at: Optional[float] = None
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

        # Determine camera provenance & details
        is_live = getattr(self._source, "is_live", False)
        camera_provenance = "REAL" if is_live else "SIMULATED"
        camera_status = "CONNECTED" if is_live else "SIMULATED"
        camera_source = getattr(self._source, "name", self.scenario)
        fps = getattr(self._source, "fps", None)

        # Detector identity and per-frame output provenance are independent:
        # motion is heuristic, while an empty model result is still model-backed.
        det_model = detector_label(self._detector)
        detector_provenance = result.detection_provenance
        if detector_provenance not in ("MODEL", "HEURISTIC", "SIMULATED", "UNAVAILABLE"):
            detector_provenance = "UNAVAILABLE"
        detector_model = det_model
        detection_status = result.detection_status

        coverage = float(depth_coverage(self._provider))
        if self.depth_provider == "oak":
            depth_prov = (
                "MEASURED"
                if self._provider is not None
                and getattr(self._provider, "is_depth_available", lambda: False)()
                and coverage > 0
                else "UNAVAILABLE"
            )
        elif self.depth_provider == "monocular":
            health = self._provider.health() if self._provider is not None else {}
            depth_prov = (
                "ESTIMATED"
                if health.get("status") == "ESTIMATED" and coverage > 0
                else "UNAVAILABLE"
            )
        elif self.depth_provider == "mock":
            depth_prov = "SIMULATED"
        else:
            depth_prov = "UNAVAILABLE"

        # Determine tracking provenance
        if detector_provenance == "MODEL" and result.detections:
            tracking_provenance = "MODEL"
        elif detector_provenance == "HEURISTIC" and result.detections:
            tracking_provenance = "HEURISTIC"
        elif detector_provenance == "SIMULATED":
            tracking_provenance = "SIMULATED"
        else:
            tracking_provenance = "UNAVAILABLE"

        # Determine risk provenance
        risk_provs = [d.risk_provenance for d in result.detections if getattr(d, "risk_provenance", None)]
        if risk_provs:
            risk_provenance = risk_provs[0]
        else:
            risk_provenance = (
                "MODEL" if detector_provenance == "MODEL"
                else "HEURISTIC" if detector_provenance == "HEURISTIC"
                else "SIMULATED" if detector_provenance == "SIMULATED"
                else "UNAVAILABLE"
            )

        # The HUD badge describes the distance data behind the decision, so it
        # follows the depth provider exactly. A live camera with mock depth is
        # still SIMULATED: a real frame must never promote fabricated distance
        # to ESTIMATED/MEASURED.
        root_provenance = depth_prov

        frame = build_frame(
            # Monotonic across a mid-run scenario switch (source.index restarts).
            seq=self.frames_published,
            scenario=self.scenario,
            depth_provider=self.depth_provider,
            provenance=root_provenance,
            decision=result.decision.action.name,
            reason=result.decision.reason or "",
            coverage=coverage,
            audio_muted=self.audio_muted,
            obstacles=self._obstacles(result),
            alert=self._alert(result),
            source_label=self._source_label,
            camera_provenance=camera_provenance,
            detector_provenance=detector_provenance,
            depth_provenance=depth_prov,
            tracking_provenance=tracking_provenance,
            risk_provenance=risk_provenance,
            fps=fps,
            camera_source=camera_source,
            detector_model=detector_model,
            camera_status=camera_status,
            detection_status=detection_status,
            model_status=(
                result.model_status
                if result.model_status is not None
                else "UNAVAILABLE"
            ),
            inference_ms=result.inference_ms,
            processing_ms=result.processing_ms,
            capture_to_processing_ms=(
                max(0.0, (time.monotonic() - result.captured_at) * 1000.0)
                if result.captured_at is not None else None
            ),
            processing_fps=self._processing_fps(),
            dropped_frames=getattr(self._source, "dropped_frames", None),
            queue_length=getattr(self._source, "queue_length", None),
        )
        self.last_frame = frame
        self.frames_published += 1
        self._bridge.publish(frame)
        return frame

    @staticmethod
    def _obstacles(result: FrameResult) -> List[Dict[str, Any]]:
        obstacles: List[Dict[str, Any]] = []
        for det in result.detections:
            region = det.region if det.region in REGIONS else "CENTER"
            obstacle: Dict[str, Any] = {
                "id": det.track_id if det.track_id is not None else 0,
                "label": det.label,
                "region": region,
                "closing_mps": float(det.closing_rate_mps or 0.0),
                "confidence": float(det.confidence),
                "detection_provenance": str(det.detection_provenance),
            }
            if det.distance is not None:
                obstacle["distance_m"] = float(det.distance)
            obstacle["distance_provenance"] = str(det.distance_provenance)
            if det.frame_index is not None:
                obstacle["frame_index"] = int(det.frame_index)
            if det.class_id is not None:
                obstacle["class_id"] = int(det.class_id)
            if det.frame_timestamp is not None:
                obstacle["frame_timestamp"] = float(det.frame_timestamp)
            # Optional detail the HUD can show; omitted when truly absent so a
            # missing value is never rendered as a real one.
            if det.track_id is not None:
                obstacle["track_id"] = int(det.track_id)
            bbox = getattr(det, "bbox", None)
            if bbox is not None:
                obstacle["bbox"] = [int(bbox.x1), int(bbox.y1),
                                    int(bbox.x2), int(bbox.y2)]
            ttc = getattr(det, "risk_ttc_s", None)
            if ttc is not None:
                obstacle["ttc_s"] = float(ttc)
            risk_level = getattr(det, "risk_level", None)
            if risk_level is not None:
                obstacle["risk_level"] = str(getattr(risk_level, "value", risk_level))
            obstacles.append(obstacle)
        return obstacles

    def _processing_fps(self) -> Optional[float]:
        now = time.monotonic()
        if self._first_publish_at is None:
            self._first_publish_at = now
            return None
        elapsed = now - self._first_publish_at
        return (self.frames_published + 1) / elapsed if elapsed > 0 else None

    @staticmethod
    def _alert(result: FrameResult) -> Optional[str]:
        return result.announcements[-1].text if result.announcements else None
