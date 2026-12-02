"""USB link-speed gate for the OAK-D stereo pipeline.

DepthAI hands back a ``UsbSpeed`` enum; ``HIGH``/``FULL``/``LOW`` are USB 2.x
and below, ``SUPER``/``SUPER_PLUS`` are USB 3.x. Project policy (README ->
Hardware deployment, config/camera.py) is that USB 2.0 is a hard failure for
the stereo pipeline, not a degraded mode: at 640x400 the stereo streams do not
fit the link, the device drops the XLink connection and DepthAI reconnects in
a loop, so the run never produces depth and never reports a clean failure.

Keeping the decision here (no DepthAI import) lets the offline test suite
cover it without hardware libraries.
"""

from __future__ import annotations

from typing import Any

USB3_SPEED_TOKEN = "SUPER"  # matches UsbSpeed.SUPER / UsbSpeed.SUPER_PLUS


def is_usb3_speed(speed: Any) -> bool:
    """True only for a confirmed USB 3.x-class link speed."""
    return USB3_SPEED_TOKEN in str(speed)


def describe_link(speed: Any) -> str:
    """Short, log-safe description of a negotiated link speed."""
    text = str(speed).replace("UsbSpeed.", "")
    return text or "UNKNOWN"
