"""
tests/conftest.py

Automatic test discovery policy (Sprint C).

`pytest.ini` owns collection: testpaths, `-m "not hardware"`, and the
marker registration. This file adds the one guarantee a declarative
option cannot express - hardware probes are never even IMPORTED.

Why that matters: every script in tests/hardware/ does `import depthai`,
builds a DepthAI pipeline, opens dai.Device() or flips
ENABLE_STEREO_HARDWARE at module import time. Collection imports the
module first and applies `-m "not hardware"` afterwards, so a marker
filter alone would already have touched the device. Collection is
therefore refused outright for that directory.

Run a probe deliberately, as a module:

    ./.venv/Scripts/python.exe -m tests.hardware.probe_depth_stream --preview

The same naming rule keeps `python -m unittest discover -s tests -t .`
safe offline: probes are named probe_*.py, which matches neither
unittest's `test*.py` pattern nor pytest's default python_files.
"""

import pytest

HARDWARE_DIR = "hardware"


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "hardware: needs the physical OAK-D over USB 3.x; never run offline",
    )


def _is_hardware(path) -> bool:
    parts = str(path).replace("\\", "/").split("/")
    return HARDWARE_DIR in parts


def pytest_ignore_collect(collection_path, config):
    """Refuse to import anything under tests/hardware/ during collection."""
    if _is_hardware(collection_path):
        return True
    return None


def pytest_collection_modifyitems(config, items):
    """
    Belt and braces: mark collected items that live in tests/hardware/.

    Unreachable while pytest_ignore_collect works, but keeps the marker
    honest if a future config re-enables collection there.
    """
    for item in items:
        if _is_hardware(getattr(item, "path", "")):
            item.add_marker(pytest.mark.hardware)
