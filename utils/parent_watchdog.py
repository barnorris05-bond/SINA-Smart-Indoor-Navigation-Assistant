"""
utils/parent_watchdog.py

Parent-death watchdog for the Python engine.

The Electron supervisor owns the engine process, but an abrupt parent death
(Task Manager kill, crashed Electron main, forced window close) can leave the
Python child running and holding the camera. The supervisor passes its own
PID with ``--parent-pid``; this module watches that process and exits the
engine when it disappears.

Safety rules:

- A missing parent is only trusted after the platform confirms it (a failed
  ``OpenProcess`` for a live parent is treated as dead only on Windows, where
  an OpenProcess failure for the *same user's* parent means it exited).
- ``parent_pid <= 0`` disables the watchdog entirely, so a hand-run engine
  never exits because of this module.
- The exit action is injectable (``exit_fn``) so tests never terminate the
  pytest process.
"""

from __future__ import annotations

import os
import sys
import threading
from typing import Callable, Optional

from utils.logger import logger

_WAIT_OBJECT_0 = 0x00000000
_SYNCHRONIZE = 0x00100000


def parent_alive(pid: int) -> bool:
    """True when the process is still running (best effort, no side effects)."""
    if pid <= 0:
        return True

    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(_SYNCHRONIZE, False, int(pid))
        if not handle:
            return False
        try:
            return kernel32.WaitForSingleObject(handle, 0) != _WAIT_OBJECT_0
        finally:
            kernel32.CloseHandle(handle)

    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True
    return True


def start_parent_watchdog(
    parent_pid: int,
    on_parent_exit: Optional[Callable[[], None]] = None,
    interval_s: float = 2.0,
    exit_fn: Callable[[int], None] = os._exit,
    stop_event: Optional[threading.Event] = None,
) -> Optional[threading.Thread]:
    """Watch ``parent_pid`` on a daemon thread; exit when it disappears.

    Returns the thread, or None when the watchdog is disabled (``pid <= 0``).
    """
    if parent_pid <= 0:
        return None

    stop_event = stop_event or threading.Event()

    def _run() -> None:
        while not stop_event.is_set():
            if not parent_alive(parent_pid):
                logger.warning(
                    f"Engine | parent process {parent_pid} is gone; "
                    "shutting the engine down to release the camera"
                )
                if on_parent_exit is not None:
                    try:
                        on_parent_exit()
                    except Exception as exc:  # never block the exit path
                        logger.debug(f"Engine | parent-exit cleanup failed: {exc}")
                exit_fn(0)
                return
            if stop_event.wait(interval_s):
                return

    thread = threading.Thread(
        target=_run, name="sina-parent-watchdog", daemon=True
    )
    thread.start()
    return thread
