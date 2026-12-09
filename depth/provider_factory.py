"""
depth/provider_factory.py
Single place where the depth backend is chosen.
Phase B..D (stereo blocked):  USE_MOCK_DEPTH = True  -> MockDepthProvider
Phase E   (USB 3.x obtained,  test_depth_stream.py PASS):
    set USE_MOCK_DEPTH = False -> OakStereoDepthProvider
Nothing downstream (fusion, navigation, audio) changes either way —
they depend only on the DepthProvider interface.

Windows Camera Compatibility (Phase W):
    get_depth_provider() now accepts either CameraManager or CameraSubsystem
    (duck-typing via hasattr check; no import-time dependency on either class).
    When a CameraSubsystem with USB backend is passed, NullDepthProvider is
    returned automatically.  All existing CameraManager behaviour is unchanged.
"""
from typing import Optional
from config.mock_depth import USE_MOCK_DEPTH
from config.camera import ENABLE_STEREO_HARDWARE
from utils.logger import logger
from depth.provider import DepthProvider
from depth.mock_provider import MockDepthProvider
from vision.distance_fusion import DistanceFusion


def get_depth_provider(camera_manager=None) -> DepthProvider:
    """
    Build the configured DepthProvider.

    camera_manager accepts:
      - None                (mock mode)
      - CameraManager       (OAK-D stereo, Phase E)
      - CameraSubsystem     (Windows Camera Compatibility)

    When a CameraSubsystem is passed and its active backend is "usb",
    NullDepthProvider is returned so the navigation pipeline can run in
    RGB-only mode without distance data.

    Pairing rule (Phase 9): USE_MOCK_DEPTH=False selects the real OAK
    stereo provider and requires ENABLE_STEREO_HARDWARE=True — if the
    hardware gate is off the provider is still built (so the factory
    remains the single swap point) but every measurement will honestly
    report UNAVAILABLE; that mismatch is reported LOUDLY here, never
    silently.
    """
    # CameraSubsystem path: delegate depth provider selection to the subsystem.
    if _is_camera_subsystem(camera_manager):
        return _get_provider_for_subsystem(camera_manager)

    if USE_MOCK_DEPTH:
        return MockDepthProvider()

    if not ENABLE_STEREO_HARDWARE:
        logger.warning(
            "CONFIG MISMATCH: USE_MOCK_DEPTH=False but "
            "ENABLE_STEREO_HARDWARE=False — stereo branch will never be "
            "built; all distances will report UNAVAILABLE (RGB-only). "
            "Enable the stereo gate (see tests/test_depth_stream.py) or "
            "set USE_MOCK_DEPTH=True."
        )

    if camera_manager is None:
        raise ValueError(
            "USE_MOCK_DEPTH is False but no camera_manager was provided "
            "for the OAK stereo backend."
        )

    # Imported here so mock-mode runs never import the DepthAI-adjacent
    # module unnecessarily.
    from depth.oak_provider import OakStereoDepthProvider
    return OakStereoDepthProvider(camera_manager)


def create_distance_fusion(camera_manager=None) -> DistanceFusion:
    """Convenience: provider + fusion configured from config files."""
    provider = get_depth_provider(camera_manager)
    return DistanceFusion(provider)


# ==========================================================
# Subsystem detection helpers
# ==========================================================

def _is_camera_subsystem(obj) -> bool:
    """
    Duck-type check: True when obj has the CameraSubsystem-specific
    'active_backend' attribute (which CameraManager does not have).
    """
    return obj is not None and hasattr(obj, "active_backend")


def _get_provider_for_subsystem(subsystem) -> DepthProvider:
    """
    Choose a depth provider based on subsystem.active_backend.

    USB backend → NullDepthProvider (subsystem already built one).
    OAK backend → OakStereoDepthProvider (delegate to CameraManager inside
                  the subsystem if available, else MockDepthProvider).
    """
    backend = subsystem.active_backend  # "oak" | "usb" | "none"

    if backend == "usb" or backend == "none":
        from depth.null_provider import NullDepthProvider
        logger.info(
            "depth/provider_factory: USB backend active — using NullDepthProvider"
        )
        return NullDepthProvider()

    # OAK backend: use real or mock depth per existing config flags.
    if USE_MOCK_DEPTH:
        return MockDepthProvider()

    # Try to reach the underlying CameraManager inside the subsystem.
    inner = getattr(subsystem, "_backend", None)
    if inner is not None and not _is_camera_subsystem(inner):
        # inner is CameraManager — build OAK provider against it.
        from depth.oak_provider import OakStereoDepthProvider
        return OakStereoDepthProvider(inner)

    # The OAK backend is active but the manager that owns its depth stream is
    # not reachable. Substituting MockDepthProvider here would put simulated
    # distances next to a real camera, which is exactly the misrepresentation
    # the depth contract forbids. Report UNAVAILABLE instead.
    from depth.null_provider import NullDepthProvider

    logger.warning(
        "depth/provider_factory: OAK backend selected but its CameraManager is "
        "not accessible — depth will report UNAVAILABLE (no simulated values)."
    )
    return NullDepthProvider()


# ==========================================================
# Explicit (CLI-driven) construction — no config-flag pairing
# ==========================================================

PROVIDER_KINDS = ("mock", "oak", "monocular")
MOCK_MODES = ("scenario", "bbox", "depthmap")


def build_provider(
    kind: str = "mock",
    *,
    camera_manager=None,
    mock_mode: Optional[str] = None,
    clock=None,
) -> DepthProvider:
    """
    Build a DepthProvider from explicit arguments (used by main.py's
    --provider flag). This is the swap point between SIMULATED, ESTIMATED,
    and MEASURED depth: everything downstream depends only on DepthProvider.

    kind="mock"       mock_mode "scenario"|"bbox" -> MockDepthProvider,
                      "depthmap" -> SyntheticDepthProvider (synthetic frames only),
                      None -> config/mock_depth.MOCK_MODE
    kind="oak"        OakStereoDepthProvider; requires a started camera manager
                      whose stereo branch was enabled (OakFrameSource(enable_stereo=True))
    kind="monocular"  MonocularDepthProvider; uses monocular metric depth model
    """
    import time as _time
    clock = clock or _time.time

    if kind == "mock":
        if mock_mode == "depthmap":
            from simulation.stubs import SyntheticDepthProvider  # lazy
            return SyntheticDepthProvider(clock=clock)
        if mock_mode not in (None, "scenario", "bbox"):
            raise ValueError(f"unknown mock mode {mock_mode!r}; expected {MOCK_MODES}")
        return MockDepthProvider(mode=mock_mode, clock=clock)

    if kind == "oak":
        if camera_manager is None:
            raise ValueError("provider 'oak' requires a started camera manager")
        from depth.oak_provider import OakStereoDepthProvider  # lazy
        return OakStereoDepthProvider(camera_manager)

    if kind == "monocular":
        from depth.monocular_provider import MonocularDepthProvider  # lazy
        return MonocularDepthProvider(clock=clock)

    raise ValueError(f"unknown provider {kind!r}; expected one of {PROVIDER_KINDS}")
