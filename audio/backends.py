"""
audio/backends.py

Speech output backends. The Speaker worker thread owns exactly one.

    Pyttsx3Backend  real text-to-speech (SAPI5 on Windows 11; pyttsx3 imported lazily)
    ConsoleBackend  log-only: writes the announcement to the log instead of speaking
                    (used for --no-audio and as automatic fallback when no TTS
                    engine is available, e.g. headless Linux)

Backends are opened/used/closed on the worker thread only.
"""

from abc import ABC, abstractmethod

from config.audio import TTS_RATE, TTS_VOLUME
from utils.logger import logger


class SpeechBackend(ABC):
    name = "backend"

    @abstractmethod
    def open(self) -> None:
        """Acquire the engine. May raise if unavailable."""

    @abstractmethod
    def say(self, text: str) -> None:
        """Speak/emit one utterance (blocking this worker thread only)."""

    def close(self) -> None:
        return None


class Pyttsx3Backend(SpeechBackend):
    name = "pyttsx3"

    def __init__(self) -> None:
        self._engine = None

    def open(self) -> None:
        import pyttsx3  # lazy: engine must live on the worker thread
        engine = pyttsx3.init()
        engine.setProperty("rate", TTS_RATE)
        engine.setProperty("volume", TTS_VOLUME)
        self._engine = engine

    def say(self, text: str) -> None:
        self._engine.say(text)
        self._engine.runAndWait()   # blocks the TTS thread only

    def close(self) -> None:
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception:
                pass
            self._engine = None


class ConsoleBackend(SpeechBackend):
    """Log-only backend: no audio device, no extra dependencies."""

    name = "console"

    def open(self) -> None:
        return None

    def say(self, text: str) -> None:
        logger.info(f"[AUDIO log-only] {text}")
