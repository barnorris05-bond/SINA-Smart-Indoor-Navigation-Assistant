"""
main.py
SINA entry point (thin CLI wrapper). All logic lives in app/.

    python main.py --help
    python main.py --headless --no-audio        # offline smoke run, no hardware
"""

import sys

from app.cli import main

if __name__ == "__main__":
    sys.exit(main())
