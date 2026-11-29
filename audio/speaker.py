"""
audio/speaker.py

Asynchronous speech worker: owns one SpeechBackend on a dedicated thread.

Design notes:
- The backend (pyttsx3/SAPI5 by default) is NOT thread-safe across engines;
  it is created, used, and closed entirely on the worker thread.
- speak() is non-blocking: it enqueues text and returns immediately, so the
  camera loop never stalls on speech synthesis or playback.
- If the backend cannot be opened (no TTS engine installed, headless Linux,
  broken audio device) the worker falls back to the log-only ConsoleBackend
  instead of dying silently, so announcements are never lost.
- The worker is a daemon thread with a join-timeout on shutdown, so even a
  wedged SAPI call cannot prevent process exit.
"""

import queue
import threading
from collections import deque
from typing import Callable, Optional

from audio.backends import ConsoleBackend, Pyttsx3Backend, SpeechBackend
from config.audio import (
    SPEECH_QUEUE_SIZE,
    SPEAKER_SHUTDOWN_TIMEOUT,
)
from utils.logger import logger


class Speaker:
    """Non-blocking speech queue backed by a single dedicated TTS thread."""

    def __init__(
        self,
        backend_factory: Optional[Callable[[], SpeechBackend]] = None,
    ) -> None:
        self._backend_factory = backend_factory or Pyttsx3Backend
        self.backend_name: Optional[str] = None   # set once the worker opened a backend
        self.spoken = deque(maxlen=50)             # recent utterances (any backend)
        self._queue: "queue.Queue[Optional[str]]" = queue.Queue(
            maxsize=SPEECH_QUEUE_SIZE
        )
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._talking = threading.Event()   # True while audio is playing

    # ======================================================
    # Lifecycle
    # ======================================================

    def start(self) -> None:
        """Spawn the background TTS worker thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, name="SINA-Speaker", daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = SPEAKER_SHUTDOWN_TIMEOUT) -> None:
        """Request shutdown and wait for the worker to finish cleanly."""
        self._stop_event.set()
        # Unblock the worker if it is waiting on an empty queue.
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        self._thread = None

    # ======================================================
    # Public API (main thread)
    # ======================================================

    def speak(self, text: str) -> bool:
        """
        Enqueue text for speech. Returns False if the queue is full
        (message dropped rather than blocking the vision loop).
        """
        if not text:
            return False
        try:
            self._queue.put_nowait(text)
            return True
        except queue.Full:
            return False

    def is_talking(self) -> bool:
        """True while an utterance is currently being spoken."""
        return self._talking.is_set()

    # ======================================================
    # Worker internals (TTS thread only)
    # ======================================================

    def _open_backend(self) -> SpeechBackend:
        """Open the configured backend; fall back to log-only on any failure."""
        try:
            backend = self._backend_factory()
            backend.open()
            return backend
        except Exception as error:
            logger.warning(
                f"Speech backend unavailable ({error}); falling back to "
                "log-only console output."
            )
            backend = ConsoleBackend()
            backend.open()
            return backend

    def _run(self) -> None:
        """Worker loop: open backend once, drain queue until stopped."""
        backend = self._open_backend()
        self.backend_name = backend.name

        while not self._stop_event.is_set():
            try:
                text = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if text is None:  # Shutdown sentinel
                break

            self._speak_one(backend, text)

        try:
            backend.close()
        except Exception:
            pass

    def _speak_one(self, backend: SpeechBackend, text: str) -> None:
        """Speak a single utterance, blocking only this worker thread."""
        self._talking.set()
        try:
            backend.say(text)
            self.spoken.append(text)
        except Exception as error:
            # Speech failure must never crash the vision loop.
            print(f"[Speaker] TTS error: {error}")
        finally:
            self._talking.clear()
