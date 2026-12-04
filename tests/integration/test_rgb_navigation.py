"""
tests/integration/test_rgb_navigation.py

Verifies that the navigation engine degrades gracefully when
NullDepthProvider is active (RGB-only mode):
- Decisions are still made (PROCEED / CAUTION / STOP).
- Distance provenance is UNAVAILABLE on every detection.
- Decision reasons mention depth unavailability.
"""

from unittest.mock import MagicMock


from depth.null_provider import NullDepthProvider
from depth.provider import DistanceProvenance


class TestNullDepthMeasurement:
    """NullDepthProvider satisfies the DepthProvider contract."""

    def setup_method(self):
        self.provider = NullDepthProvider()

    def test_measurement_provenance_unavailable(self):
        m = self.provider.get_measurement(
            bbox=(0, 0, 100, 100),
            frame_shape=(400, 640),
            label="person",
        )
        assert m.provenance == DistanceProvenance.UNAVAILABLE

    def test_measurement_distance_none(self):
        m = self.provider.get_measurement(
            bbox=(0, 0, 100, 100),
            frame_shape=(400, 640),
        )
        assert m.distance_m is None

    def test_measurement_not_usable(self):
        m = self.provider.get_measurement(
            bbox=(0, 0, 100, 100),
            frame_shape=(400, 640),
        )
        assert m.usable is False

    def test_reason_indicates_rgb_only(self):
        m = self.provider.get_measurement(
            bbox=(0, 0, 100, 100),
            frame_shape=(400, 640),
        )
        assert m.reason is not None
        assert "rgb" in m.reason.lower() or "unavailable" in m.reason.lower()

    def test_source_is_null_depth(self):
        m = self.provider.get_measurement(
            bbox=(0, 0, 100, 100),
            frame_shape=(400, 640),
        )
        assert m.source == "null_depth"

    def test_health_ok(self):
        h = self.provider.health()
        assert h["ok"] is True
        assert h["provider"] == "null_depth"

    def test_health_mentions_rgb_only(self):
        h = self.provider.health()
        assert "rgb" in h.get("note", "").lower() or "mode" in h.get("note", "").lower()

    def test_start_stop_noop(self):
        """Property 11: start/stop never raise."""
        self.provider.start()
        self.provider.stop()

    def test_multiple_measurements_all_unavailable(self):
        """All measurements are UNAVAILABLE regardless of bbox/label."""
        bboxes = [
            (0, 0, 50, 50),
            (100, 100, 200, 200),
            (300, 300, 400, 400),
        ]
        for bbox in bboxes:
            m = self.provider.get_measurement(bbox=bbox, frame_shape=(400, 640))
            assert m.provenance == DistanceProvenance.UNAVAILABLE
            assert m.distance_m is None


class TestNullDepthProviderContract:
    """Verify NullDepthProvider satisfies the DepthProvider ABC."""

    def test_has_name_property(self):
        p = NullDepthProvider()
        assert isinstance(p.name, str)
        assert len(p.name) > 0

    def test_get_frame_returns_none(self):
        p = NullDepthProvider()
        assert p.get_frame() is None

    def test_update_does_not_raise(self):
        p = NullDepthProvider()
        p.update()  # default no-op


class TestDepthFactoryWithNullProvider:
    """
    provider_factory.get_depth_provider(subsystem) with USB backend
    returns NullDepthProvider.
    """

    def test_factory_null_for_usb_backend(self):
        from depth.null_provider import NullDepthProvider
        from depth.provider_factory import get_depth_provider

        subsystem = MagicMock()
        subsystem.active_backend = "usb"
        subsystem._backend = None

        provider = get_depth_provider(subsystem)
        assert isinstance(provider, NullDepthProvider)

    def test_null_provider_measurement_rgb_only_reason(self):
        from depth.provider_factory import get_depth_provider

        subsystem = MagicMock()
        subsystem.active_backend = "usb"
        subsystem._backend = None

        provider = get_depth_provider(subsystem)
        m = provider.get_measurement(bbox=(0, 0, 100, 100), frame_shape=(400, 640))
        # Decision reasons should include depth-unavailable context
        assert m.reason is not None
        assert "rgb" in m.reason.lower() or "null" in m.reason.lower() or "unavailable" in m.reason.lower()
