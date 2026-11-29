import { useEffect, useRef, useState } from 'react';
import type { AlertEntry } from '../types/notch';

const BARS = 32;
const SPEAK_MS = 1600;

/** Drives Waveform/VoiceOrb from spoken-alert events (SINA TTS) instead of the microphone. */
export function useAlertWaveform(latest: AlertEntry | undefined, muted: boolean) {
  const [speaking, setSpeaking] = useState(false);
  const [waveform, setWaveform] = useState<number[]>(() => new Array(BARS).fill(0));
  const [volume, setVolume] = useState(0);
  const lastId = useRef<number | null>(null);

  useEffect(() => {
    if (!latest || muted || latest.id === lastId.current) return;
    lastId.current = latest.id;
    setSpeaking(true);
    const t0 = performance.now();
    const iv = window.setInterval(() => {
      const t = performance.now() - t0;
      if (t > SPEAK_MS) {
        window.clearInterval(iv);
        setSpeaking(false);
        setWaveform(new Array(BARS).fill(0));
        setVolume(0);
        return;
      }
      const env = Math.sin((Math.PI * t) / SPEAK_MS);
      setWaveform(Array.from({ length: BARS }, () => Math.min(1, env * (0.25 + Math.random() * 0.75))));
      setVolume(env * 0.7);
    }, 80);
    return () => window.clearInterval(iv);
  }, [latest, muted]);

  return { speaking, waveform, volume };
}
