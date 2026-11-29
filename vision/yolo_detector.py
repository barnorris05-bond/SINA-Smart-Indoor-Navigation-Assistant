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
      1. an absolute path that exists
      2. <project root>/<weights>
      3. <project root>/models/<file name>
      4. an existing path relative to the cwd (explicit user choice)
    If nothing exists the bare name is returned and Ultralytics may
    download a known model name; a warning is logged.
    """
    candidate = Path(weights) if weights else Path(DEFAULT_WEIGHTS)
    if candidate.is_absolute():
        if candidate.exists():
            return str(candidate)
    else:
        for path in (PROJECT_ROOT / candidate,
                     PROJECT_ROOT / "models" / candidate.name,
                     candidate):
            if path.exists():
                return str(path.resolve())
    logger.warning(
        f"YOLO weights not found locally: {candidate} (searched project root "
        f"{PROJECT_ROOT} and models/); Ultralytics may try to download it."
    )
    return str(candidate)


class YOLODetector(ObjectDetector):
    """
    YOLO11-based object detector.
    """

    def __init__(self, model_name: Union[str, Path] = DEFAULT_WEIGHTS):
        self.model_name = str(model_name)
        self.model_path: Optional[str] = None
        self.model = None
        self.loaded = False

    def load_model(self) -> None:
        """Load YOLO11 model."""
        try:
            from ultralytics import YOLO
        except ImportError as error:
            raise RuntimeError(
                "Ultralytics is not installed (pip install ultralytics). "
                "Use --detector truth|none to run without YOLO."
            ) from error
        self.model_path = resolve_weights(self.model_name)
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
                label = result.names[cls]

                # Confidence filtering
                if conf < 0.5:   # Filter weak detections
                    continue

                detections.append(
                    DetectedObject(
                        label=label,
                        confidence=conf,
                        bbox=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2)
                    )
                )

        return detections
