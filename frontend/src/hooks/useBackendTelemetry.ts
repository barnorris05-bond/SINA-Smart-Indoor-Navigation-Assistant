import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type {
  AlertEntry, Controls, LinkMode, Provenance, TelemetryFrame,
} from '../types/notch';
import { getTelemetryUrl, postControl } from '../services/backendApi';
import { createSimulator } from '../services/simulator';

const DEFAULT_CONTROLS: Controls = {
  scenario: 'approaching_person',
  depth_provider: 'mock',
  audio_muted: false,
};
const STALE_AFTER_MS = 1500;
const RETRY_MS = 4000;
const BOOT_GRACE_MS = 1200;
const MAX_ALERTS = 30;

export function useBackendTelemetry() {
  const [mode, setMode] = useState<LinkMode>('connecting');
  const [frame, setFrame] = useState<TelemetryFrame | null>(null);
  const [alerts, setAlerts] = useState<AlertEntry[]>([]);
  const [controls, setControls] = useState<Controls>(DEFAULT_CONTROLS);
  const [now, setNow] = useState(() => Date.now());

  const controlsRef = useRef(controls);
  controlsRef.current = controls;
  const modeRef = useRef<LinkMode>('connecting');
  const lastFrameAt = useRef(0);
  const alertId = useRef(0);

  const updateMode = (m: LinkMode) => {
    modeRef.current = m;
    setMode(m);
  };

  useEffect(() => {
    let cancelled = false;
    let es: EventSource | null = null;
    let simTimer: number | undefined;
    let retryTimer: number | undefined;
    const sim = createSimulator();

    const pushFrame = (f: TelemetryFrame) => {
      lastFrameAt.current = Date.now();
      setFrame(f);
      if (f.alert) {
        const text = f.alert;
        setAlerts((prev) =>
          [{ id: ++alertId.current, ts: f.ts, text, decision: f.decision }, ...prev].slice(0, MAX_ALERTS),
        );
      }
    };

    const stopSim = () => {
      if (simTimer !== undefined) {
        window.clearInterval(simTimer);
        simTimer = undefined;
      }
    };
    const startSim = () => {
      if (simTimer !== undefined || cancelled) return;
      updateMode('demo');
      simTimer = window.setInterval(() => pushFrame(sim.next(controlsRef.current)), 200);
    };

    const connect = () => {
      if (cancelled) return;
      es = new EventSource(getTelemetryUrl());
      es.onmessage = (ev) => {
        try {
          const f = JSON.parse(ev.data) as TelemetryFrame;
          stopSim();
          updateMode('live');
          pushFrame(f);
        } catch {
          /* ignore malformed frame */
        }
      };
      es.onerror = () => {
        es?.close();
        es = null;
        startSim();
        retryTimer = window.setTimeout(connect, RETRY_MS);
      };
    };

    connect();
    const bootTimer = window.setTimeout(() => {
      if (lastFrameAt.current === 0) startSim();
    }, BOOT_GRACE_MS);
    const clock = window.setInterval(() => setNow(Date.now()), 500);

    return () => {
      cancelled = true;
      es?.close();
      stopSim();
      window.clearTimeout(retryTimer);
      window.clearTimeout(bootTimer);
      window.clearInterval(clock);
    };
  }, []);

  const setControl = useCallback((patch: Partial<Controls>) => {
    setControls((prev) => ({ ...prev, ...patch }));
    if (modeRef.current === 'live') {
      postControl(patch).catch(() => {
        /* bridge may be read-only; frame fields stay the source of truth */
      });
    }
  }, []);

  const frameAgeMs = lastFrameAt.current ? now - lastFrameAt.current : null;
  const stale = mode === 'live' && frameAgeMs !== null && frameAgeMs > STALE_AFTER_MS;
  const provenance: Provenance | null = frame ? (stale ? 'STALE' : frame.provenance) : null;

  // In live mode the backend frame is the source of truth for what is active.
  const effectiveControls: Controls = useMemo(
    () =>
      mode === 'live' && frame
        ? { scenario: frame.scenario, depth_provider: frame.depth_provider, audio_muted: frame.audio_muted }
        : controls,
    [mode, frame, controls],
  );

  const isExternalSource = frame?.scenario === '__external__';

  return { mode, frame, provenance, alerts, controls: effectiveControls, setControl, frameAgeMs, isExternalSource };
}
