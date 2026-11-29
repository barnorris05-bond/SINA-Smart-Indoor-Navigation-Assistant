"""
SINA audio subsystem (Phase 1).

Public API: AudioManager, build_audio_manager (tts | console | off).
"""

from audio.audio_manager import AudioManager, build_audio_manager

__all__ = ["AudioManager", "build_audio_manager"]
