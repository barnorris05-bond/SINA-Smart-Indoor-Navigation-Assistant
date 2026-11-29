import { useEffect, useRef } from 'react';
import type { Decision, Region } from '../types/notch';

/**
 * useSpatialAudio
 * Generates directional earcons (<150ms) using Web Audio StereoPannerNode
 * with immediate STOP preemption and optional device vibration.
 */
export function useSpatialAudio(
  decision: Decision | null,
  region: Region = 'CENTER',
  muted: boolean = false,
) {
  const audioCtxRef = useRef<AudioContext | null>(null);
  const lastDecisionRef = useRef<Decision | null>(null);

  useEffect(() => {
    if (muted || !decision || decision === lastDecisionRef.current) {
      lastDecisionRef.current = decision;
      return;
    }
    lastDecisionRef.current = decision;

    // Haptic feedback if supported (navigator.vibrate)
    if (typeof navigator !== 'undefined' && 'vibrate' in navigator) {
      try {
        if (decision === 'STOP') {
          navigator.vibrate([150, 50, 150]); // urgent pulse
        } else if (decision === 'SLOW_DOWN') {
          navigator.vibrate(80);
        } else if (decision === 'MOVE_LEFT' || decision === 'MOVE_RIGHT') {
          navigator.vibrate(40);
        }
      } catch {
        /* ignore vibration error */
      }
    }

    try {
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (!AudioCtx) return;
      if (!audioCtxRef.current) {
        audioCtxRef.current = new AudioCtx();
      }
      const ctx = audioCtxRef.current;
      if (ctx.state === 'suspended') {
        ctx.resume().catch(() => {});
      }

      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      // Pan: LEFT = -0.8, CENTER = 0, RIGHT = 0.8
      let panVal = 0.0;
      if (region === 'LEFT' || decision === 'MOVE_LEFT') panVal = -0.75;
      else if (region === 'RIGHT' || decision === 'MOVE_RIGHT') panVal = 0.75;

      let panner: StereoPannerNode | null = null;
      if (ctx.createStereoPanner) {
        panner = ctx.createStereoPanner();
        panner.pan.setValueAtTime(panVal, now);
      }

      if (decision === 'STOP') {
        // High-pitch urgent double pip
        osc.type = 'sawtooth';
        osc.frequency.setValueAtTime(880, now);
        osc.frequency.setValueAtTime(440, now + 0.06);
        gain.gain.setValueAtTime(0.3, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.14);
      } else if (decision === 'SLOW_DOWN') {
        osc.type = 'sine';
        osc.frequency.setValueAtTime(440, now);
        gain.gain.setValueAtTime(0.2, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.12);
      } else {
        // Directional cue
        osc.type = 'sine';
        osc.frequency.setValueAtTime(600, now);
        gain.gain.setValueAtTime(0.15, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.10);
      }

      if (panner) {
        osc.connect(panner);
        panner.connect(gain);
      } else {
        osc.connect(gain);
      }
      gain.connect(ctx.destination);

      osc.start(now);
      osc.stop(now + 0.15);
    } catch {
      /* Audio context blocked or error */
    }
  }, [decision, region, muted]);
}
