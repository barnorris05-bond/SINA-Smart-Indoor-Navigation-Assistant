/**
 * frontend/src/hooks/useCameraStatus.ts
 *
 * Subscribes to the camera bridge WebSocket (/ws/status on port 8766) and
 * exposes the current CameraState. Reconnects automatically on disconnect
 * using the same exponential-backoff pattern as useBackendTelemetry.
 *
 * Honesty rules:
 *  - A status is only "live" while messages keep arriving. If the bridge goes
 *    quiet for STALE_AFTER_MS the state is marked offline instead of leaving a
 *    stale CONNECTED badge on screen.
 *  - Exactly one WebSocket subscription exists per mounted hook: the effect
 *    owns the socket and the retry timer, and cleanup closes both.
 *  - Display modes without an engine (the browser simulator) pass
 *    `{ enabled: false }`. The hook then reports a SIMULATOR state and never
 *    opens a socket, so a missing engine is not misreported as a dead camera.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import type { CameraState } from '../types/camera';
import { CAMERA_STATUS_STALE_AFTER_MS } from '../services/cameraDiagnostics';

const CAMERA_HTTP_URL = 'http://127.0.0.1:8766';
const CAMERA_WS_URL = 'ws://127.0.0.1:8766/ws/status';
const RETRY_BASE_MS = 1000;
const RETRY_MAX_MS = 16000;
/**
 * Until the first status arrives the bridge is probably just not listening
 * yet (the engine starts a few seconds after Electron), so a long backoff
 * would leave the HUD saying "Camera offline" long after the bridge is up.
 * Keep retrying quickly while provisioning; use the full backoff only after
 * a connection that already worked has dropped.
 */
const RETRY_MAX_MS_BEFORE_FIRST_CONNECT = 2000;
const RETRY_JITTER_MS = 400;
/**
 * No status message for this long means the bridge is gone, not the camera.
 * The value lives in cameraDiagnostics so the HUD chip and the expanded
 * diagnostics panel cannot apply different staleness rules.
 */
const STALE_AFTER_MS = CAMERA_STATUS_STALE_AFTER_MS;

const DEFAULT_STATE: CameraState = {
  status: 'DISCONNECTED',
  backend: 'none',
  depthStatus: 'DEPTH_DISABLED',
  retryCount: 0,
  lastError: null,
  errorCode: null,
  errorHint: null,
  fpsCapture: null,
  availableDevices: [],
  backendName: null,
  resolution: null,
  negotiatedFps: null,
  bridgeOnline: false,
};

function mapRawStatus(raw: Record<string, unknown>): CameraState {
  return {
    status: (raw.status as CameraState['status']) ?? 'DISCONNECTED',
    backend: (raw.backend as CameraState['backend']) ?? 'none',
    depthStatus: (raw.depth_status as CameraState['depthStatus']) ?? 'DEPTH_DISABLED',
    retryCount: typeof raw.retry_count === 'number' ? raw.retry_count : 0,
    lastError: typeof raw.last_error === 'string' ? raw.last_error : null,
    errorCode: typeof raw.error_code === 'string' ? raw.error_code : null,
    errorHint: typeof raw.error_hint === 'string' ? raw.error_hint : null,
    fpsCapture: typeof raw.fps_capture === 'number' ? raw.fps_capture : null,
    availableDevices: Array.isArray(raw.available_devices)
      ? (raw.available_devices as number[])
      : [],
    backendName: typeof raw.backend_name === 'string' ? raw.backend_name : null,
    resolution:
      Array.isArray(raw.resolution) && raw.resolution.length === 2
        ? (raw.resolution as [number, number])
        : null,
    negotiatedFps:
      typeof raw.negotiated_fps === 'number' ? raw.negotiated_fps : null,
    bridgeOnline: true,
  };
}

export interface CameraStatusOptions {
  /**
   * False in the browser simulator, where no engine or camera bridge exists.
   * Defaults to true (desktop and packaged app).
   */
  enabled?: boolean;
}

/**
 * State reported when there is no engine to ask. `SIMULATED` is the honest
 * answer: the HUD is showing synthetic frames, not a physical camera.
 */
const BROWSER_SIMULATOR_STATE: CameraState = {
  ...DEFAULT_STATE,
  status: 'SIMULATED',
  environment: 'browser',
};

export interface CameraStatusHandle {
  camera: CameraState;
  /** Ask the engine to reset (stop, rediscover, start) the camera. */
  retry: () => void;
}

export function useCameraStatus(
  { enabled = true }: CameraStatusOptions = {},
): CameraStatusHandle {
  const [state, setState] = useState<CameraState>(
    enabled ? DEFAULT_STATE : BROWSER_SIMULATOR_STATE,
  );
  const retryDelay = useRef(RETRY_BASE_MS);
  const wsRef = useRef<WebSocket | null>(null);
  const retryTimer = useRef<number | null>(null);
  const cancelled = useRef(false);
  const lastMessageAt = useRef(0);
  const everConnected = useRef(false);

  useEffect(() => {
    cancelled.current = false;

    if (!enabled) {
      setState(BROWSER_SIMULATOR_STATE);
      return () => {
        cancelled.current = true;
      };
    }

    function connect() {
      if (cancelled.current) return;

      const ws = new WebSocket(CAMERA_WS_URL);
      wsRef.current = ws;

      ws.onmessage = (event) => {
        try {
          const raw = JSON.parse(event.data as string) as Record<string, unknown>;
          lastMessageAt.current = Date.now();
          everConnected.current = true;
          setState(mapRawStatus(raw));
          retryDelay.current = RETRY_BASE_MS;
        } catch {
          // Ignore malformed messages
        }
      };

      ws.onclose = () => {
        if (cancelled.current) return;
        wsRef.current = null;
        lastMessageAt.current = 0;
        setState((prev) =>
          prev.bridgeOnline
            ? { ...DEFAULT_STATE, lastError: 'Camera bridge offline' }
            : prev,
        );
        const jitter = Math.random() * RETRY_JITTER_MS;
        const maxDelay = everConnected.current
          ? RETRY_MAX_MS
          : RETRY_MAX_MS_BEFORE_FIRST_CONNECT;
        retryTimer.current = window.setTimeout(() => {
          retryDelay.current = Math.min(retryDelay.current * 2, maxDelay);
          connect();
        }, retryDelay.current + jitter);
      };

      ws.onerror = () => {
        // onerror always precedes onclose; let onclose drive reconnect
        ws.close();
      };
    }

    connect();

    // A bridge that stops sending (process frozen, half-open socket) must not
    // keep advertising a live camera.
    const staleCheck = window.setInterval(() => {
      if (lastMessageAt.current === 0) return;
      if (Date.now() - lastMessageAt.current <= STALE_AFTER_MS) return;
      lastMessageAt.current = 0;
      setState((prev) =>
        prev.bridgeOnline
          ? { ...DEFAULT_STATE, lastError: 'Camera status stopped updating' }
          : prev,
      );
    }, 1000);

    return () => {
      cancelled.current = true;
      window.clearInterval(staleCheck);
      if (retryTimer.current !== null) {
        clearTimeout(retryTimer.current);
        retryTimer.current = null;
      }
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [enabled]);

  const retry = useCallback(() => {
    // No engine to reset in the browser simulator.
    if (!enabled) return;
    // The reset runs in the engine; the next status message reports the result.
    fetch(`${CAMERA_HTTP_URL}/camera/reset`, { method: 'POST' }).catch(() => {
      setState((prev) => ({
        ...prev,
        bridgeOnline: false,
        lastError: 'Camera bridge offline',
      }));
    });
  }, [enabled]);

  return { camera: state, retry };
}

export default useCameraStatus;
