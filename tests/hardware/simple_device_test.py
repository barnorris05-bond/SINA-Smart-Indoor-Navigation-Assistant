import depthai as dai

device = dai.Device()
print("Device connected successfully!")
print("MX ID:", device.getMxId())
device.close()

# Hardware probe: never collected by a default pytest run (tests/conftest.py).
import pytest  # noqa: E402

pytestmark = pytest.mark.hardware
