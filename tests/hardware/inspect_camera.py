import depthai as dai

pipeline = dai.Pipeline()

cam = pipeline.create(dai.node.Camera)

print(type(cam))

print("\nAvailable methods:\n")

print(dir(cam))

# Hardware probe: never collected by a default pytest run (tests/conftest.py).
import pytest  # noqa: E402

pytestmark = pytest.mark.hardware
