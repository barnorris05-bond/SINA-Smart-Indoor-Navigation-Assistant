"""
tests/test_detectors_offline.py

Offline tests for the Phase 9 detectors.

No weights, no camera, no network, no ultralytics: the ONNX decoder is
driven through a stub net so every YOLOv8/v11 output layout is exercised,
and motion detection runs on synthetic frames.
"""

import numpy as np
import pytest

from vision.motion_detector import MotionObstacleDetector
from vision.onnx_detector import ONNXDetector


class _StubNet:
    def __init__(self, preds):
        self.preds = preds
        self.input = None

    def setInput(self, blob):  # noqa: N802 - mirrors cv2.dnn_Net
        self.input = blob

    def forward(self):
        return self.preds


def _predictions(anchors: int = 8400, classes: int = 80) -> np.ndarray:
    """One 'person' at centre (320, 240), 200x400, score 0.9 -> (84, 8400)."""
    preds = np.zeros((4 + classes, anchors), dtype=np.float32)
    preds[0, 0], preds[1, 0], preds[2, 0], preds[3, 0] = 320, 240, 200, 400
    preds[4, 0] = 0.9  # class 0 == person
    return preds


def _detector(preds) -> ONNXDetector:
    det = ONNXDetector()
    det.loaded = True
    det.net = _StubNet(preds)
    return det


@pytest.mark.parametrize("layout", ["channels_first", "anchors_first", "no_batch"])
def test_decodes_every_yolo_output_layout(layout):
    preds = _predictions()
    if layout == "channels_first":
        preds = preds[None, ...]        # (1, 84, 8400)
    elif layout == "anchors_first":
        preds = preds.T[None, ...]      # (1, 8400, 84)
    # else: (84, 8400) with the batch dimension dropped

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    detections = _detector(preds).detect(frame)

    assert len(detections) == 1
    det = detections[0]
    assert det.label == "person"
    assert det.confidence == pytest.approx(0.9, abs=1e-6)
    # 640x640 blob -> 640x480 frame is a vertical 0.75 scale, no crop.
    assert (det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2) == (220, 30, 420, 330)


def test_rejects_an_output_that_is_not_yolo():
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    with pytest.raises(RuntimeError):
        _detector(np.zeros((1, 2, 3), dtype=np.float32)).detect(frame)


def test_non_finite_rows_and_empty_output_produce_no_detections():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    nan_coords = _predictions()
    nan_coords[0, 0] = np.nan
    assert _detector(nan_coords[None, ...]).detect(frame) == []

    assert _detector(np.zeros((1, 84, 8400), dtype=np.float32)).detect(frame) == []


def test_motion_detector_finds_a_new_foreground_object():
    det = MotionObstacleDetector()
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    for _ in range(8):
        det.detect(blank)  # learn the empty background

    frame = blank.copy()
    frame[140:340, 240:440] = 255
    detections = det.detect(frame)

    assert detections, "a new 200x200 region must be reported"
    assert all(d.label == "obstacle" for d in detections)
    assert any(d.bbox.x1 <= 300 <= d.bbox.x2 and d.bbox.y1 <= 200 <= d.bbox.y2
               for d in detections)
