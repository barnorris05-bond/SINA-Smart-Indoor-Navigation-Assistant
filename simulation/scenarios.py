"""
simulation/scenarios.py

Scenario model for the synthetic scene generator. A scenario is a set
of TrackSpecs (objects that appear, move linearly toward a final
position/distance, and optionally vanish). Pure data + arithmetic: no
RNG, no clocks, no I/O except explicit JSON load/save. The same
scenario always yields exactly the same frames.

Scenario JSON (also accepted by `main.py --replay FILE.json`):

    {"name": "...", "description": "...", "width": 640, "height": 400,
     "fps": 15.0, "num_frames": 90,
     "tracks": [{"label": "person",
                 "start_bbox": [x1,y1,x2,y2], "end_bbox": [x1,y1,x2,y2],
                 "start_distance_m": 5.0, "end_distance_m": 0.8,
                 "appear_frame": 0, "arrive_frame": 70, "vanish_frame": null,
                 "confidence": 0.9}]}
"""

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BBox = Tuple[int, int, int, int]
MAX_DISTANCE_M = 20.0


class ScenarioError(ValueError):
    """Invalid scenario definition or file."""


@dataclass(frozen=True)
class TrackSpec:
    label: str
    start_bbox: BBox
    end_bbox: BBox
    start_distance_m: float
    end_distance_m: float
    appear_frame: int = 0
    arrive_frame: Optional[int] = None   # None -> last frame of the scenario
    vanish_frame: Optional[int] = None   # None -> stays until the end
    confidence: float = 0.9

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "start_bbox": list(self.start_bbox),
            "end_bbox": list(self.end_bbox),
            "start_distance_m": self.start_distance_m,
            "end_distance_m": self.end_distance_m,
            "appear_frame": self.appear_frame,
            "arrive_frame": self.arrive_frame,
            "vanish_frame": self.vanish_frame,
            "confidence": self.confidence,
        }

    @staticmethod
    def from_dict(d: dict) -> "TrackSpec":
        try:
            return TrackSpec(
                label=str(d["label"]),
                start_bbox=tuple(int(v) for v in d["start_bbox"]),
                end_bbox=tuple(int(v) for v in d.get("end_bbox", d["start_bbox"])),
                start_distance_m=float(d["start_distance_m"]),
                end_distance_m=float(d.get("end_distance_m", d["start_distance_m"])),
                appear_frame=int(d.get("appear_frame", 0)),
                arrive_frame=(None if d.get("arrive_frame") is None
                              else int(d["arrive_frame"])),
                vanish_frame=(None if d.get("vanish_frame") is None
                              else int(d["vanish_frame"])),
                confidence=float(d.get("confidence", 0.9)),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ScenarioError(f"invalid track definition: {error!r}") from error


@dataclass(frozen=True)
class TrackState:
    """A track's pose at one frame (output of Scenario.states_at)."""

    label: str
    bbox: BBox
    distance_m: float
    confidence: float


@dataclass(frozen=True)
class Scenario:
    name: str
    num_frames: int
    tracks: Tuple[TrackSpec, ...] = ()
    description: str = ""
    width: int = 640
    height: int = 400
    fps: float = 15.0

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ScenarioError("width/height must be positive")
        if self.num_frames <= 0:
            raise ScenarioError("num_frames must be positive")
        if not (self.fps > 0 and math.isfinite(self.fps)):
            raise ScenarioError("fps must be a positive finite number")
        for t in self.tracks:
            self._validate_track(t)

    def _validate_track(self, t: TrackSpec) -> None:
        if not t.label:
            raise ScenarioError("track label must be non-empty")
        for box in (t.start_bbox, t.end_bbox):
            if len(box) != 4:
                raise ScenarioError(f"{t.label}: bbox needs 4 values")
            x1, y1, x2, y2 = box
            if not (0 <= x1 < x2 <= self.width and 0 <= y1 < y2 <= self.height):
                raise ScenarioError(
                    f"{t.label}: bbox {box} must satisfy 0<=x1<x2<={self.width}, "
                    f"0<=y1<y2<={self.height}")
        for d in (t.start_distance_m, t.end_distance_m):
            if not (math.isfinite(d) and 0.0 < d <= MAX_DISTANCE_M):
                raise ScenarioError(
                    f"{t.label}: distance must be in (0, {MAX_DISTANCE_M}] m")
        if not (0.0 < t.confidence <= 1.0):
            raise ScenarioError(f"{t.label}: confidence must be in (0, 1]")
        arrive = self._arrive(t)
        if t.appear_frame < 0 or arrive < t.appear_frame:
            raise ScenarioError(f"{t.label}: need 0 <= appear_frame <= arrive_frame")
        if t.vanish_frame is not None and t.vanish_frame <= t.appear_frame:
            raise ScenarioError(f"{t.label}: vanish_frame must be > appear_frame")

    def _arrive(self, t: TrackSpec) -> int:
        return self.num_frames - 1 if t.arrive_frame is None else t.arrive_frame

    def states_at(self, frame_index: int) -> List[TrackState]:
        """Visible tracks at frame_index (deterministic linear interpolation)."""
        out: List[TrackState] = []
        for t in self.tracks:
            if frame_index < t.appear_frame:
                continue
            if t.vanish_frame is not None and frame_index >= t.vanish_frame:
                continue
            arrive = self._arrive(t)
            span = arrive - t.appear_frame
            u = 1.0 if span <= 0 else min(1.0, (frame_index - t.appear_frame) / span)
            bbox = tuple(
                int(round(a + (b - a) * u)) for a, b in zip(t.start_bbox, t.end_bbox)
            )
            dist = t.start_distance_m + (t.end_distance_m - t.start_distance_m) * u
            out.append(TrackState(t.label, bbox, round(dist, 3), t.confidence))
        return out

    # -- serialization -------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "name": self.name, "description": self.description,
            "width": self.width, "height": self.height, "fps": self.fps,
            "num_frames": self.num_frames,
            "tracks": [t.to_dict() for t in self.tracks],
        }

    @staticmethod
    def from_dict(d: dict) -> "Scenario":
        try:
            return Scenario(
                name=str(d.get("name", "custom")),
                description=str(d.get("description", "")),
                width=int(d.get("width", 640)),
                height=int(d.get("height", 400)),
                fps=float(d.get("fps", 15.0)),
                num_frames=int(d["num_frames"]),
                tracks=tuple(TrackSpec.from_dict(t) for t in d.get("tracks", [])),
            )
        except (KeyError, TypeError, ValueError) as error:
            if isinstance(error, ScenarioError):
                raise
            raise ScenarioError(f"invalid scenario: {error!r}") from error


def load_scenario(path) -> Scenario:
    p = Path(path)
    if not p.is_file():
        raise ScenarioError(f"scenario file not found: {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ScenarioError(f"cannot read scenario {p}: {error}") from error
    if not isinstance(data, dict):
        raise ScenarioError("scenario JSON must be an object")
    return Scenario.from_dict(data)


def save_scenario(scenario: Scenario, path) -> None:
    Path(path).write_text(
        json.dumps(scenario.to_dict(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8")


# ==========================================================
# Built-in scenarios (640x400 @ 15 fps; lanes: LEFT<213, CENTER<426)
# ==========================================================

def _builtin() -> Dict[str, Scenario]:
    s: List[Scenario] = [
        Scenario(
            name="corridor_clear", num_frames=60,
            description="Empty corridor; expect CONTINUE only.",
        ),
        Scenario(
            name="approaching_person", num_frames=90,
            description="A person walks straight at the camera from 5 m to 0.8 m "
                        "(CENTER lane): expect escalation to SLOW_DOWN then STOP.",
            tracks=(TrackSpec(
                "person", (295, 170, 345, 300), (190, 20, 450, 400),
                5.0, 0.8, appear_frame=0, arrive_frame=70),),
        ),
        Scenario(
            name="crossing_chair", num_frames=75,
            description="A chair slides left-to-right across the view at 2 m.",
            tracks=(TrackSpec(
                "chair", (10, 220, 130, 380), (500, 220, 620, 380),
                2.0, 2.0, appear_frame=0, arrive_frame=70),),
        ),
        Scenario(
            name="static_hazards", num_frames=45,
            description="Table left (2 m), chair right (1.5 m), door center (3.5 m).",
            tracks=(
                TrackSpec("table", (10, 230, 190, 370), (10, 230, 190, 370), 2.0, 2.0),
                TrackSpec("chair", (470, 210, 620, 380), (470, 210, 620, 380), 1.5, 1.5),
                TrackSpec("door", (270, 60, 370, 300), (270, 60, 370, 300), 3.5, 3.5),
            ),
        ),
        Scenario(
            name="mixed", num_frames=120,
            description="Far door; a chair crosses; a person enters on the right "
                        "and approaches the center lane, then leaves.",
            tracks=(
                TrackSpec("door", (280, 90, 360, 260), (280, 90, 360, 260),
                          4.0, 4.0),
                TrackSpec("chair", (10, 240, 120, 370), (480, 240, 590, 370),
                          2.2, 2.2, appear_frame=10, arrive_frame=70,
                          vanish_frame=75),
                TrackSpec("person", (540, 150, 590, 290), (260, 40, 430, 400),
                          4.5, 0.9, appear_frame=45, arrive_frame=100,
                          vanish_frame=115),
            ),
        ),
    ]
    return {sc.name: sc for sc in s}


BUILTIN_SCENARIOS: Dict[str, Scenario] = _builtin()
DEFAULT_SCENARIO = "mixed"


def scenario_names() -> List[str]:
    return sorted(BUILTIN_SCENARIOS)


def get_scenario(name: str) -> Scenario:
    try:
        return BUILTIN_SCENARIOS[name]
    except KeyError:
        raise ScenarioError(
            f"unknown scenario {name!r}; available: {', '.join(scenario_names())}"
        ) from None
