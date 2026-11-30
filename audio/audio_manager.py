"""
audio/audio_manager.py

Facade coordinating the announcement pipeline:

    NavigationDecision -> Announcer (gate) -> Speaker (async TTS thread)

main.py touches ONLY this class. Clean shutdown is guaranteed by
shutdown(), which stops the TTS thread before the process exits.
"""

import threading
import time
from collections import deque, namedtuple
from typing import Optional

from audio.backends import ConsoleBackend
from audio.speaker import Speaker
from audio.announcer import Announcer
from utils.logger import logger


# One announced utterance (for HUD alert logs, headless reports, tests).
Announcement = namedtuple("Announcement", "timestamp action text")

AUDIO_MODES = ("tts", "console", "off")


class AudioManager:
    """Single entry point for spoken navigation guidance."""

    def __init__(self, enabled: bool = True, clock=time.time,
                 speaker: Optional[Speaker] = None,
                 speak_simulated_distance: bool = True) -> None:
        # clock is injectable for deterministic tests; production uses time.time.
        self.enabled = enabled
        self._clock = clock
        self._announcer = Announcer(clock=clock,
                                    speak_simulated_distance=speak_simulated_distance)
        self._speaker = speaker if speaker is not None else Speaker()
        self._lock = threading.Lock()
        # Every announcement that passed the gate (spoken or log-only).
        self.recent = deque(maxlen=20)
        self.announcement_count = 0

    def set_simulated_distance_speech(self, enabled: bool) -> None:
        """Live runs disable spoken mock distances (they are placeholders)."""
        self._announcer.speak_simulated_distance = bool(enabled)

    # ======================================================
    # Lifecycle
    # ======================================================

    def start(self) -> None:
        """Start the background TTS thread."""
        if not self.enabled:
            return
        self._speaker.start()

    def shutdown(self) -> None:
        """Stop the TTS thread cleanly (call from main's finally block)."""
        self._speaker.stop()

    # ======================================================
    # Per-frame API (called every loop iteration; MUST be fast)
    # ======================================================

    def update(self, decision) -> None:
        """
        Feed the current NavigationDecision. Non-blocking; internally
        decides whether anything is spoken this frame.
        """
        if not self.enabled:
            return

        with self._lock:
            text = self._announcer.evaluate(decision)

        if text is None:
            return

        # Log suppression decisions implicitly: log the spoken ones only,
        # keeping per-frame logging quiet per project logging rules.
        logger.info(f"Audio | {decision.action.name} | \"{text}\"")
        self.recent.append(Announcement(self._clock(), decision.action.name, text))
        self.announcement_count += 1
        self._speaker.speak(text)

    # ======================================================
    # Introspection
    # ======================================================

    def is_speaking(self) -> bool:
        return self._speaker.is_talking()

    def reset(self) -> None:
        """Clear announcement state (after outages, mode switches, ...)."""
        with self._lock:
            self._announcer.reset()


def build_audio_manager(mode: str = "tts", clock=time.time) -> AudioManager:
    """
    mode "tts"     real speech (pyttsx3/SAPI5); auto-falls back to log-only
                   if no engine can be opened
    mode "console" log-only backend (what `--no-audio` selects)
    mode "off"     announcements disabled entirely
    """
    if mode == "tts":
        return AudioManager(clock=clock)
    if mode == "console":
        return AudioManager(clock=clock, speaker=Speaker(ConsoleBackend))
    if mode == "off":
        return AudioManager(enabled=False, clock=clock)
    raise ValueError(f"unknown audio mode {mode!r}; expected one of {AUDIO_MODES}")
