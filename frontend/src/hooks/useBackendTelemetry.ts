import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type {
  AlertEntry, Controls, LinkMode, Provenance, TelemetryFrame,
} from '../types/notch';
import { getAuthToken, getBaseUrl, getTelemetryUrl, postControl, shouldAutoConnect, onBridgeConfigChange } from '../services/backendApi';
import { createSimulator } from '../services/simulator';
import type { SimulatorProfile } from '../services/simulator';
import { isTelemetryFrame, staleTelemetryFrame } from '../services/telemetryState';

const DEFAULT_CONTROLS: Controls = {
  scenario: 'approaching_person',
  depth_provider: 'mock',
  audio_muted: false,
};
const STALE_AFTER_MS = 1500;
const RETRY_MS = 2000;
const MAX_ALERTS = 30;

export function useBackendTelemetry() {
  const [mode, setMode] = useState<LinkMode>('connecting');
  const [frame, setFrame] = useState<TelemetryFrame | null>(null);
  const [alerts, setAlerts] = useState<AlertEntry[]>([]);
  const [controls, setControls] = useState<Controls>(DEFAULT_CONTROLS);
  const [simulatorProfile, setSimulatorProfileState] = useState<SimulatorProfile>('normal');
  const [now, setNow] = useState(() => Date.now());

  const controlsRef = useRef(controls);
  controlsRef.current = controls;
  const simulatorProfileRef = useRef(simulatorProfile);
  simulatorProfileRef.current = simulatorProfile;
  const simulatorRef = useRef<ReturnType<typeof createSimulator> | null>(null);
  const modeRef = useRef<LinkMode>('connecting');
  const lastFrameAt = useRef(0);
  const alertId = useRef(0);
  const connectAttempts = useRef(0);

  const updateMode = (m: LinkMode) => {
    modeRef.current = m;
    setMode(m);
  };

  useEffect(() => {
    let cancelled = false;
    let abortController: AbortController | null = null;
    let simTimer: number | undefined;
    let retryTimer: number | undefined;
    const sim = createSimulator();
    simulatorRef.current = sim;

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
      simTimer = window.setInterval(
        () => pushFrame(sim.next(controlsRef.current, simulatorProfileRef.current)),
        200,
      );
    };

    if (!shouldAutoConnect()) {
      // Running on public origin without explicit bridge endpoint -> run demo safely
      startSim();
      const clock = window.setInterval(() => setNow(Date.now()), 500);
      return () => {
        cancelled = true;
        stopSim();
        window.clearInterval(clock);
      };
    }

    // Try loopback permission query if available in Chromium
    if (typeof navigator !== 'undefined' && 'permissions' in navigator && navigator.permissions?.query) {
      try {
        (navigator.permissions.query as any)({ name: 'loopback-network' }).catch(() => {});
      } catch {
        // Ignored if unsupported
      }
    }

    // Exactly one stream loop may exist: without this generation guard every
    // bridge-config change (and every aborted attempt) started another retry
    // chain, so failures piled up and the demo fallback triggered in seconds
    // even while a healthy bridge was reachable.
    let generation = 0;
    let warnedInvalidTelemetry = false;

    const connectFetchStream = async (myGeneration: number) => {
      if (cancelled || myGeneration !== generation) return;
      if (abortController) {
        abortController.abort();
      }
      abortController = new AbortController();
      const token = getAuthToken();
      const headers: Record<string, string> = { Accept: 'text/event-stream' };
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
      // No `targetAddressSpace` hint here: Chromium validates it against
      // IPAddressSpace, where 'loopback' is not a member, so setting it made
      // the fetch throw synchronously and the HUD could never attach.
      const fetchOpts: RequestInit = {
        signal: abortController.signal,
        headers,
      };

      try {
        const res = await fetch(getTelemetryUrl(), fetchOpts);
        if (!res.ok || !res.body) {
          throw new Error(`HTTP ${res.status}`);
        }
        stopSim();
        if (modeRef.current !== 'live') {
          // Leaving the simulator for the real bridge: simulator alerts were
          // synthetic, so they must not sit in the live alert history.
          setAlerts([]);
        }
        updateMode('live');
        connectAttempts.current = 0;

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (!cancelled && myGeneration === generation) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop() ?? '';

          for (const line of lines) {
            const trimmed = line.trim();
            if (trimmed.startsWith('data: ')) {
              let parsed: unknown;
              try {
                parsed = JSON.parse(trimmed.slice(6));
              } catch {
                parsed = null;
              }
              if (!isTelemetryFrame(parsed)) {
                updateMode('stale');
                if (!warnedInvalidTelemetry) {
                  console.warn('SINA bridge sent an invalid telemetry frame; waiting for valid data.');
                  warnedInvalidTelemetry = true;
                }
                continue;
              }
              warnedInvalidTelemetry = false;
              pushFrame(parsed);
              if (modeRef.current !== 'live') {
                updateMode('live');
              }
            }
          }
        }
      } catch (err: any) {
        if (cancelled || myGeneration !== generation) return;
        // Fail-safe link loss handling:
        // If we were previously live, transition to STALE, freeze last frame, withdraw decision,
        // and NEVER switch to demo/simulator.
        if (modeRef.current === 'live' || modeRef.current === 'stale') {
          updateMode('stale');
        } else {
          // If we never connected initially: in Electron wait longer for the
          // supervisor to finish starting the engine (~10-15 s) before ever
          // showing a simulator, so a slow start is not mistaken for a crash.
          connectAttempts.current += 1;
          const isElectron = typeof window !== 'undefined' && !!(window as any).electronAPI;
          if (!isElectron || connectAttempts.current > 15) {
            startSim();
          }
        }
      } finally {
        if (!cancelled && myGeneration === generation) {
          retryTimer = window.setTimeout(() => connectFetchStream(myGeneration), RETRY_MS);
        }
      }
    };

    // Listen for dynamic bridge token / port registration (from Electron IPC)
    const reconnect = () => {
      generation += 1;
      if (retryTimer !== undefined) {
        window.clearTimeout(retryTimer);
        retryTimer = undefined;
      }
      if (abortController) abortController.abort();
      connectFetchStream(generation);
    };

    const unsubBridge = onBridgeConfigChange(() => {
      if (!cancelled) reconnect();
    });

    reconnect();
    const clock = window.setInterval(() => setNow(Date.now()), 500);

    return () => {
      cancelled = true;
      unsubBridge();
      if (simulatorRef.current === sim) simulatorRef.current = null;
      if (abortController) {
        abortController.abort();
      }
      stopSim();
      window.clearTimeout(retryTimer);
      window.clearInterval(clock);
    };
  }, []);

  const setControl = useCallback((patch: Partial<Controls>) => {
    const isBrowser = typeof window !== 'undefined' && !window.electronAPI;
    if (
      isBrowser &&
      modeRef.current === 'demo' &&
      (patch.scenario !== undefined || patch.depth_provider !== undefined)
    ) {
      simulatorRef.current?.reset();
      setAlerts([]);
    }
    setControls((prev) => ({ ...prev, ...patch }));
    if (modeRef.current === 'live') {
      postControl(patch).catch(() => {
        /* bridge may be read-only; frame fields stay the source of truth */
      });
    }
  }, []);

  const setSimulatorProfile = useCallback((profile: SimulatorProfile) => {
    simulatorRef.current?.reset();
    setAlerts([]);
    setSimulatorProfileState(profile);
  }, []);

  // A frame can arrive after the last 500ms clock tick, so clamp: a negative
  // "ms ago" in the diagnostics drawer is nonsense.
  const frameAgeMs = lastFrameAt.current ? Math.max(0, now - lastFrameAt.current) : null;
  const isStale = mode === 'stale' || (mode === 'live' && frameAgeMs !== null && frameAgeMs > STALE_AFTER_MS);
  const effectiveMode: LinkMode = isStale ? 'stale' : mode;

  // Under STALE condition: withdraw active decision (null -> 'Waiting') to prevent acting on stale data
  const effectiveFrame: TelemetryFrame | null = useMemo(() => {
    if (!frame) return null;
    if (effectiveMode === 'stale') {
      return staleTelemetryFrame(frame);
    }
    return frame;
  }, [frame, effectiveMode]);

  const provenance: Provenance | null = effectiveFrame ? effectiveFrame.provenance : null;

  // In live mode the backend frame is the source of truth for what is active.
  const effectiveControls: Controls = useMemo(
    () =>
      (effectiveMode === 'live' || effectiveMode === 'stale') && effectiveFrame
        ? {
            scenario: effectiveFrame.scenario,
            depth_provider: effectiveFrame.depth_provider,
            audio_muted: effectiveFrame.audio_muted,
          }
        : controls,
    [effectiveMode, effectiveFrame, controls],
  );

  const isExternalSource = effectiveFrame?.scenario === '__external__';

  return {
    mode: effectiveMode,
    frame: effectiveFrame,
    provenance,
    alerts,
    controls: effectiveControls,
    setControl,
    frameAgeMs,
    isExternalSource,
    simulatorProfile,
    setSimulatorProfile,
  };
}
