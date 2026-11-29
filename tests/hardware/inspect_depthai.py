import depthai as dai

print("=" * 50)
print("DepthAI Version:", dai.__version__)
print("=" * 50)

print("\nPipeline Class")
print(dai.Pipeline)

print("\nAvailable Nodes")

for node in dir(dai.node):
    if not node.startswith("_"):
        print(node)

# Hardware probe: never collected by a default pytest run (tests/conftest.py).
import pytest  # noqa: E402

pytestmark = pytest.mark.hardware
