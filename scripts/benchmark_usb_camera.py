"""
scripts/benchmark_usb_camera.py

Benchmark USB camera performance: capture FPS, latency, encoding time.
"""
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from camera.usb_provider import USBCameraProvider


def benchmark(device_index=0, num_frames=100):
    """Benchmark USB camera capture performance."""
    print(f"Benchmarking USB camera {device_index} over {num_frames} frames...")

    provider = USBCameraProvider(device_index=device_index)

    try:
        provider.start()
        time.sleep(1.0)  # Warmup

        if provider.status != "CONNECTED":
            print(f"ERROR: Camera status is {provider.status}")
            return 1

        latencies = []
        start = time.monotonic()
        frames_captured = 0

        for i in range(num_frames):
            frame_start = time.monotonic()
            frame = provider.get_rgb_frame()

            if frame is not None:
                latency = (time.monotonic() - frame_start) * 1000.0
                latencies.append(latency)
                frames_captured += 1

            time.sleep(0.01)  # ~30fps poll rate

        elapsed = time.monotonic() - start
        fps = frames_captured / elapsed if elapsed > 0 else 0

        print("\nResults:")
        print(f"  Frames captured: {frames_captured}/{num_frames}")
        print(f"  Elapsed time: {elapsed:.2f}s")
        print(f"  Measured FPS: {fps:.1f}")

        if latencies:
            print("  Frame latency:")
            print(f"    Mean: {sum(latencies)/len(latencies):.2f}ms")
            print(f"    Min:  {min(latencies):.2f}ms")
            print(f"    Max:  {max(latencies):.2f}ms")
            print(f"    P95:  {sorted(latencies)[int(len(latencies)*0.95)]:.2f}ms")

        if fps < 20:
            print(f"\nWARNING: FPS below 20 ({fps:.1f})")

        return 0

    finally:
        provider.stop()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Benchmark USB camera")
    parser.add_argument("--device", type=int, default=0, help="Camera index")
    parser.add_argument("--frames", type=int, default=100, help="Frames to capture")
    args = parser.parse_args()

    sys.exit(benchmark(args.device, args.frames))