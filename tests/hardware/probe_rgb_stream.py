

# Hardware probe: never collected by a default pytest run (tests/conftest.py).
import pytest  # noqa: E402

pytestmark = pytest.mark.hardware
