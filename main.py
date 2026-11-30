"""
main.py
SINA entry point (thin CLI wrapper). All logic lives in app/.

    python main.py --help
    python main.py --headless --no-audio        # offline smoke run, no hardware
"""

import os
import sys

# An embedded/portable Python (the packaged app ships one) runs in isolated
# mode: its ``._pth`` file replaces sys.path and no script directory is added.
# Make the engine tree importable regardless of how it was launched.
_ENGINE_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ENGINE_ROOT not in sys.path:
    sys.path.insert(0, _ENGINE_ROOT)

from app.cli import main  # noqa: E402 - import after sys.path setup

if __name__ == "__main__":
    sys.exit(main())
