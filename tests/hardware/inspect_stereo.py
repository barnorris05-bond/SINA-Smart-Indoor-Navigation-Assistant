import depthai as dai

print("=" * 60)
print("StereoDepth Inspection")
print("=" * 60)

print("\nStereoDepth methods:\n")

print(dir(dai.node.StereoDepth))

# Hardware probe: never collected by a default pytest run (tests/conftest.py).
import pytest  # noqa: E402

pytestmark = pytest.mark.hardware
