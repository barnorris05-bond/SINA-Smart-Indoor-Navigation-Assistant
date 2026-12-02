"""
vision/yolo_detector.py
YOLO11 detector implementation.
Uses Ultralytics YOLO for real object detection.

Ultralytics/PyTorch are imported lazily (inside load_model) so this
module - and everything that imports it - loads without them. Model
weights are resolved relative to the PROJECT ROOT, never the current
working directory (see resolve_weights).
"""

from pathlib import Path
from typing import List, Optional, Union

import numpy as np

from utils.logger import logger
from .object_detector import ObjectDetector, DetectedObject, BoundingBox

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WEIGHTS = "yolo11n.pt"


def resolve_weights(weights: Union[str, Path, None] = None) -> str:
    """
    Locate YOLO weights independent of the current working directory.

    Search order:
      1. an absolute path (returned as given, even when missing)
      2. <project root>/<weights>
      3. <project root>/models/<file name>
      4. an existing path relative to the cwd (explicit user choice)

    When nothing exists, a relative name is still anchored at the project
    root, so the result never depends on the cwd. This matters for a clean
    checkout, which ships no weights at all: resolving to the bare name there
    made the path cwd-relative again, which is the exact bug this function
    exists to prevent. The detector refuses to pass a missing path to
    Ultralytics, which otherwise may download weights.
    """
    candidate = Path(weights) if weights else Path(DEFAULT_WEIGHTS)
    if candidate.is_absolute():
        if not candidate.exists():
            logger.warning(
                f"YOLO weights not found locally: {candidate}; model "
                f"initialization requires a local file."
            )
        return str(candidate)

    root_candidate = PROJECT_ROOT / candidate
    models_candidate = PROJECT_ROOT / "models" / candidate.name
    for path in (root_candidate, models_candidate):
        if path.exists():
            return str(path.resolve())
    if candidate.exists():                 # explicit path relative to the cwd
        return str(candidate.resolve())

    logger.warning(
        f"YOLO weights not found locally: {candidate} (searched project root "
        f"{PROJECT_ROOT} and models/); model initialization requires a local file."
    )
    return str(root_candidate)


class YOLODetector(ObjectDetector):
    """
    YOLO11-based object detector.
    """

    provenance = "MODEL"
    source_id = "yolo"

    def __init__(self, model_name: Union[str, Path] = DEFAULT_WEIGHTS):
        self.model_name = str(model_name)
        self.model_path: Optional[str] = None
        self.model = None
        self.loaded = False

    def load_model(self) -> None:
        """Load YOLO11 model."""
        self.model_path = resolve_weights(self.model_name)
        if not Path(self.model_path).is_file():
            raise RuntimeError(
                f"YOLO model file not found: {self.model_name}. Install an authorized "
                "weights file locally; automatic model downloads are disabled."
            )
        try:
            from ultralytics import YOLO
        except ImportError as error:
            raise RuntimeError(
                "Ultralytics is not installed (pip install ultralytics). "
                "Use --detector truth|none to run without YOLO."
            ) from error
        print(f"[YOLODetector] Loading {self.model_path}...")
        self.model = YOLO(self.model_path)
        self.loaded = True
        print(f"[YOLODetector] {self.model_name} loaded successfully.")

    def detect(self, frame: np.ndarray) -> List[DetectedObject]:
        """
        Detect objects using YOLO11.
        """
        if not self.loaded:
            self.load_model()

        results = self.model(frame, verbose=False)

        detections = []

        for result in results:
            for box in result.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                conf = float(box.conf[0])
                cls = int(box.cls[0])
                names = result.names
                try:
                    label = names[cls] if cls >= 0 else None
                except (KeyError, IndexError, TypeError):
                    label = None
                if label is None:
                    raise RuntimeError(f"YOLO returned unknown class id {cls}")
                if not isinstance(label, str) or not label.strip():
                    raise RuntimeError(f"YOLO returned invalid label for class id {cls}")

                # Confidence filtering
                if not np.isfinite(conf) or not 0.0 <= conf <= 1.0:
                    raise RuntimeError(f"YOLO returned invalid confidence {conf}")
                if conf < 0.5:   # Filter weak detections
                    continue

                detections.append(
                    DetectedObject(
                        label=label,
                        confidence=conf,
                        bbox=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2),
                        class_id=cls,
                    )
                )

        return detections
