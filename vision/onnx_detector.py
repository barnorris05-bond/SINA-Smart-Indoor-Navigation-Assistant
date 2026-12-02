"""
vision/onnx_detector.py

OpenCV DNN-based ONNX Object Detector (Phase 9).
Runs modern YOLOv8/YOLO11 ONNX models without PyTorch or Ultralytics dependencies,
executing directly through cv2.dnn at high FPS on standard CPU.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Union

import numpy as np

from utils.logger import logger
from vision.object_detector import BoundingBox, DetectedObject, ObjectDetector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ONNX_MODEL = "yolov8n.onnx"

COCO_CLASSES = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light",
    "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
    "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove", "skateboard", "surfboard",
    "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
    "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone",
    "microwave", "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors", "teddy bear",
    "hair drier", "toothbrush"
]


def resolve_onnx_model(model_name: Union[str, Path, None] = None) -> Optional[str]:
    """Search for ONNX weights in project root and models/."""
    candidate = Path(model_name) if model_name else Path(DEFAULT_ONNX_MODEL)
    if candidate.is_absolute() and candidate.exists():
        return str(candidate)

    for path in (
        PROJECT_ROOT / candidate,
        PROJECT_ROOT / "models" / candidate.name,
        PROJECT_ROOT / "models" / candidate,
        candidate,
    ):
        if path.exists():
            return str(path.resolve())
    return None


class ONNXDetector(ObjectDetector):
    """Real-time object detector using OpenCV DNN and ONNX models."""

    provenance = "MODEL"
    source_id = "onnx"

    def __init__(
        self,
        model_path: Union[str, Path, None] = None,
        conf_threshold: float = 0.35,
        nms_threshold: float = 0.45,
        input_size: int = 640,
    ) -> None:
        self.model_name = str(model_path) if model_path else DEFAULT_ONNX_MODEL
        self.conf_threshold = float(conf_threshold)
        self.nms_threshold = float(nms_threshold)
        self.input_size = int(input_size)
        self.net = None
        self.loaded = False
        self.resolved_path: Optional[str] = None

    def load_model(self) -> None:
        import cv2

        self.resolved_path = resolve_onnx_model(self.model_name)
        if not self.resolved_path:
            raise RuntimeError(
                f"ONNX model file not found: {self.model_name}. Looked in {PROJECT_ROOT} and models/."
            )

        logger.info(f"ONNXDetector | Loading ONNX model from {self.resolved_path}...")
        try:
            self.net = cv2.dnn.readNetFromONNX(self.resolved_path)
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            self.loaded = True
            logger.info("ONNXDetector | Model loaded successfully on OpenCV DNN CPU.")
        except Exception as exc:
            raise RuntimeError(f"Failed to load ONNX model via cv2.dnn: {exc}") from exc

    def detect(self, frame: np.ndarray) -> List[DetectedObject]:
        if not self.loaded:
            self.load_model()

        if frame is None or frame.size == 0:
            return []

        import cv2

        h, w = frame.shape[:2]
        # Prepare 640x640 letterbox blob
        blob = cv2.dnn.blobFromImage(
            frame,
            scalefactor=1.0 / 255.0,
            size=(self.input_size, self.input_size),
            swapRB=True,
            crop=False,
        )
        self.net.setInput(blob)
        preds = np.asarray(self.net.forward())

        # YOLOv8/v11 exports differ: (1, 84, 8400), (1, 8400, 84), and some
        # converters drop the batch dimension. Normalise to (N, 4 + classes),
        # where N is the (much larger) anchor count, before decoding.
        if preds.ndim == 3:
            preds = preds[0]
        if preds.ndim != 2 or preds.shape[1] < 5:
            raise RuntimeError(
                f"unsupported ONNX output shape {preds.shape}; expected YOLO "
                "(1, 4+classes, anchors) or (1, anchors, 4+classes)"
            )
        if preds.shape[0] < preds.shape[1]:
            preds = preds.T

        boxes_xywh = []
        confidences = []
        class_ids = []

        x_scale = w / float(self.input_size)
        y_scale = h / float(self.input_size)

        for row in preds:
            # A malformed row must never become a bogus box.
            if not np.isfinite(row[:4]).all():
                continue
            scores = row[4:]
            cls_id = int(np.argmax(scores))
            conf = float(scores[cls_id])
            if (
                np.isfinite(conf)
                and 0.0 <= conf <= 1.0
                and conf >= self.conf_threshold
            ):
                cx, cy, bw, bh = row[0], row[1], row[2], row[3]
                if bw <= 0 or bh <= 0:
                    continue
                x1 = int((cx - bw / 2.0) * x_scale)
                y1 = int((cy - bh / 2.0) * y_scale)
                bw_scaled = int(bw * x_scale)
                bh_scaled = int(bh * y_scale)

                boxes_xywh.append([x1, y1, bw_scaled, bh_scaled])
                confidences.append(conf)
                class_ids.append(cls_id)

        if not boxes_xywh:
            return []

        indices = cv2.dnn.NMSBoxes(
            boxes_xywh,
            confidences,
            score_threshold=self.conf_threshold,
            nms_threshold=self.nms_threshold,
        )

        detections: List[DetectedObject] = []
        if len(indices) == 0:
            return detections

        # OpenCV NMSBoxes returns flat list or array of indices
        idx_list = indices.flatten() if hasattr(indices, "flatten") else indices

        for idx in idx_list:
            bx, by, bw, bh = boxes_xywh[idx]
            x1 = max(0, min(w - 1, bx))
            y1 = max(0, min(h - 1, by))
            x2 = max(x1 + 1, min(w, bx + bw))
            y2 = max(y1 + 1, min(h, by + bh))

            cid = class_ids[idx]
            label = COCO_CLASSES[cid] if 0 <= cid < len(COCO_CLASSES) else f"object_{cid}"
            confidence = confidences[idx]

            detections.append(
                DetectedObject(
                    label=label,
                    confidence=float(confidence),
                    bbox=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2),
                    class_id=cid,
                )
            )

        return detections
