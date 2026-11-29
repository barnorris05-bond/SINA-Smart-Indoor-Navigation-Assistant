"""
tests/test_audio_backends.py

Audio backend abstraction: log-only fallback, factory modes, announcement
recording. No sound device or pyttsx3 required.
"""

import time
import unittest

from audio.audio_manager import AudioManager, build_audio_manager
from audio.backends import ConsoleBackend, SpeechBackend
from audio.speaker import Speaker
from navigation.navigation_types import NavigationAction
from navigation.navigator import NavigationDecision


def _wait(cond, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


class BrokenBackend(SpeechBackend):
    name = "broken"

    def open(self):
        raise RuntimeError("no TTS engine")

    def say(self, text):  # pragma: no cover
        raise AssertionError("must not be used")


class RaisingSayBackend(SpeechBackend):
    name = "flaky"

    def __init__(self):
        self.calls = 0

    def open(self):
        pass

    def say(self, text):
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("audio device vanished")


def _stop(text="Obstacle", action=NavigationAction.STOP):
    return NavigationDecision(action=action, reason=text, priority=100)


class TestSpeakerBackends(unittest.TestCase):
    def test_default_backend_is_not_opened_until_started(self):
        s = Speaker()
        self.assertIsNone(s.backend_name)

    def test_console_backend_speaks_via_worker(self):
        s = Speaker(ConsoleBackend)
        s.start()
        try:
            self.assertTrue(s.speak("Path clear."))
            self.assertTrue(_wait(lambda: list(s.spoken) == ["Path clear."]))
            self.assertEqual(s.backend_name, "console")
        finally:
            s.stop()

    def test_unavailable_engine_falls_back_to_log_only(self):
        s = Speaker(BrokenBackend)
        s.start()
        try:
            s.speak("Stop.")
            self.assertTrue(_wait(lambda: s.backend_name == "console"))
            self.assertTrue(_wait(lambda: "Stop." in list(s.spoken)))
        finally:
            s.stop()

    def test_say_failure_never_kills_the_worker(self):
        s = Speaker(RaisingSayBackend)
        s.start()
        try:
            s.speak("first")
            s.speak("second")
            self.assertTrue(_wait(lambda: "second" in list(s.spoken)))
            self.assertNotIn("first", list(s.spoken))   # failed utterance not recorded
        finally:
            s.stop()


class TestAudioManagerModes(unittest.TestCase):
    def test_factory_modes(self):
        self.assertTrue(build_audio_manager("tts").enabled)
        self.assertTrue(build_audio_manager("console").enabled)
        self.assertFalse(build_audio_manager("off").enabled)
        with self.assertRaises(ValueError):
            build_audio_manager("loud")

    def test_off_mode_announces_nothing(self):
        a = build_audio_manager("off")
        a.update(_stop())
        self.assertEqual(a.announcement_count, 0)
        self.assertEqual(len(a.recent), 0)

    def test_console_mode_records_announcements_and_gates_repeats(self):
        t = [0.0]
        a = build_audio_manager("console", clock=lambda: t[0])
        a.start()
        try:
            a.update(_stop())
            a.update(_stop())                       # same state, inside cooldown
            self.assertEqual(a.announcement_count, 1)
            ann = a.recent[-1]
            self.assertEqual(ann.action, "STOP")
            self.assertEqual(ann.timestamp, 0.0)
            self.assertTrue(ann.text)
            t[0] = 5.0
            a.update(_stop())                       # cooldown elapsed
            self.assertEqual(a.announcement_count, 2)
        finally:
            a.shutdown()

    def test_custom_speaker_injection(self):
        sp = Speaker(ConsoleBackend)
        a = AudioManager(speaker=sp)
        self.assertIs(a._speaker, sp)


if __name__ == "__main__":
    unittest.main(verbosity=2)
