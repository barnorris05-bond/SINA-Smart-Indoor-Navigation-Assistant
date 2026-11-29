import depthai as dai

print("=" * 60)
print("MonoCamera Inspection")
print("=" * 60)

print(type(dai.node.MonoCamera))
print()
print(dir(dai.node.MonoCamera))

# Hardware probe: never collected by a default pytest run (tests/conftest.py).
import pytest  # noqa: E402

pytestmark = pytest.mark.hardware
