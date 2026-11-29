"""One-command launcher: starts SINA with telemetry, waits 1.5 s, then opens the Electron notch.

Usage
    python run_sina_notch.py                                 # defaults: approaching_person, port 8765
    python run_sina_notch.py --scenario mixed --no-audio
    python run_sina_notch.py --port 8791 --headless
    python run_sina_notch.py --video corridor.mp4            # external source (needs yolo weights)

Press Ctrl+C to shut both processes down cleanly.
"""

import argparse
import signal
import subprocess
import sys
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Start SINA + the Electron notch HUD together.",
    )
    parser.add_argument("--telemetry-port", "--port", dest="telemetry_port",
                        type=int, default=8765, metavar="PORT",
                        help="telemetry bridge port (default: 8765)")
    parser.add_argument("--scenario", default="approaching_person",
                        help="synthetic scenario (default: approaching_person)")
    parser.add_argument("--no-audio", action="store_true",
                        help="disable TTS in SINA")
    parser.add_argument("--headless", action="store_true",
                        help="run SINA without a visualisation window")
    parser.add_argument("--webcam", default=None, metavar="INDEX_OR_URL",
                        help="webcam device index or IP stream URL")
    parser.add_argument("--provider", default=None,
                        help="depth provider (mock, oak, monocular)")
    args, extra_args = parser.parse_known_args()

    root = Path(__file__).resolve().parent

    # Locate the venv Python.
    if sys.platform == "win32":
        venv_py = root / ".venv" / "Scripts" / "python.exe"
    else:
        venv_py = root / ".venv" / "bin" / "python"

    if not venv_py.exists():
        print(f"error: venv Python not found at {venv_py}", file=sys.stderr)
        print("Run: py -3.13 -m venv .venv && .venv\\Scripts\\pip install -r requirements-dev.txt",
              file=sys.stderr)
        sys.exit(1)

    # Build the SINA command.
    sina_cmd = [
        str(venv_py), "main.py",
        "--telemetry-port", str(args.telemetry_port),
        *(["--webcam", str(args.webcam)] if args.webcam is not None else ["--scenario", args.scenario]),
        *(["--provider", str(args.provider)] if args.provider is not None else []),
        *(["--no-audio"] if args.no_audio else []),
        *(["--headless"] if args.headless else []),
        *extra_args,
    ]

    print(f"[launcher] Starting SINA: {' '.join(sina_cmd)}")
    sina = subprocess.Popen(sina_cmd, cwd=root)

    print(f"[launcher] Waiting 1.5 s for the telemetry bridge to come up on :{args.telemetry_port} …")
    time.sleep(1.5)

    # Build the Electron command.
    frontend_dir = root / "frontend"
    electron_cmd = ["npm", "run", "electron:dev"]
    use_shell = sys.platform == "win32"
    print(f"[launcher] Starting Electron notch: {' '.join(electron_cmd)} (cwd={frontend_dir})")
    electron = subprocess.Popen(electron_cmd, cwd=frontend_dir, shell=use_shell)

    # --- signal handling ---------------------------------------------------
    def shutdown(signum=None, frame=None) -> None:
        print("\n[launcher] Shutting down …")
        for proc in (sina, electron):
            if proc.poll() is None:
                proc.terminate()
        time.sleep(3)
        for proc in (sina, electron):
            if proc.poll() is None:
                proc.kill()

    signal.signal(signal.SIGINT, shutdown)
    try:
        signal.signal(signal.SIGTERM, shutdown)
    except AttributeError:
        pass  # SIGTERM not available on this platform

    # Block until Electron exits, then clean up SINA.
    try:
        electron.wait()
    except KeyboardInterrupt:
        pass
    finally:
        shutdown()

    print("[launcher] Done.")


if __name__ == "__main__":
    main()
