import depthai as dai

pipeline = dai.Pipeline()

cam = pipeline.create(dai.node.Camera)

print("=" * 60)
print("Camera.build Inspection")
print("=" * 60)

help(cam.build)

# Hardware probe: never collected by a default pytest run (tests/conftest.py).
import pytest  # noqa: E402

pytestmark = pytest.mark.hardware
