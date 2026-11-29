"""
tests/test_webcam_source.py

Tests for WebcamFrameSource and CLI --webcam integration (Phase 13 / Wave 2).
"""

from unittest.mock import MagicMock, patch
import numpy as np
import pytest

from app.cli import build_parser, plan_run, CliError
from camera.device import FrameSourceError
from camera.webcam import WebcamFrameSource


def test_cli_parser_webcam():
    p = build_parser()
    args = p.parse_args(["--webcam", "0", "--headless"])
    assert args.webcam == "0"
    plan = plan_run(args)
    assert plan.source_kind == "webcam"
    assert plan.path == 0

    args_url = p.parse_args(["--webcam", "http://192.168.1.50:8080/video", "--headless"])
    plan_url = plan_run(args_url)
    assert plan_url.source_kind == "webcam"
    assert plan_url.path == "http://192.168.1.50:8080/video"


def test_cli_webcam_rejects_loop():
    p = build_parser()
    args = p.parse_args(["--webcam", "0", "--loop"])
    with pytest.raises(CliError):
        plan_run(args)


def test_webcam_source_open_failure():
    mock_cv2 = MagicMock()
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = False
    mock_cv2.VideoCapture.return_value = mock_cap

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=99)
        with pytest.raises(FrameSourceError):
            src.open()


def test_webcam_source_read_frame():
    fake_img = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_cv2 = MagicMock()
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.read.return_value = (True, fake_img)
    mock_cv2.VideoCapture.return_value = mock_cap

    with patch("camera.webcam._require_cv2", return_value=mock_cv2):
        src = WebcamFrameSource(source=0)
        src.open()
        try:
            frame = src.read()
            assert frame is not None
            assert frame.image.shape == (480, 640, 3)
            assert frame.source == "webcam:0"
            assert src.is_live is True
        finally:
            src.close()
