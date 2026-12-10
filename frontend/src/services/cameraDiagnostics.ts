/**
 * frontend/src/services/cameraDiagnostics.ts
 *
 * One authoritative answer to "what is the camera doing right now".
 *
 * The live state comes from the camera IPC bridge (see useCameraStatus). A
 * telemetry frame's `camera_status` is frozen at capture time, so it is
 * historical data: it may be shown as history but can never answer the live
 * question. Both the compact HUD chip (CameraStatusIndicator) and the expanded
 * diagnostics panel (ExpandedPanel) derive their state from
 * `describeLiveCamera`, so the two surfaces cannot disagree.
 */

import type { CameraBackend, CameraState } from '../types/camera';
import type { TelemetryFrame } from '../types/notch';

/**
 * No camera status message for this long means the bridge is gone, not the
 * camera. Shared with useCameraStatus so the chip and diagnostics apply the
 * same staleness policy.
 */
export const CAMERA_STATUS_STALE_AFTER_MS = 4000;

/** Loopback address of the engine's camera IPC bridge (fixed by the engine). */
export const CAMERA_BRIDGE_ENDPOINT = '127.0.0.1:8766';

/**
 * Current camera state. `UNKNOWN` is the honest answer while the bridge is
 * unreachable or has gone quiet; it is never used for a reported state.
 */
export type CameraStatusToken =
  | 'CONNECTED'
  | 'DISCONNECTED'
  | 'ERROR'
  | 'SIMULATED'
  | 'UNKNOWN';

export interface LiveCameraDescriptor {
  token: CameraStatusToken;
  /**
   * True when a fresh hardware status backs the token. False for UNKNOWN (no
   * fresh bridge status) and for the browser simulator (no hardware at all).
   */
  live: boolean;
  /** Short text for the compact HUD chip. */
  label: string;
  /** Supporting detail (capture backend, mode, or failure hint). */
  detail: string | null;
  fps: number | null;
  backendLabel: string | null;
}

export const CAMERA_BACKEND_LABELS: Record<CameraBackend, string> = {
  oak: 'OAK-D',
  usb: 'USB',
  none: 'None',
};

export function describeLiveCamera(
  camera: CameraState | null | undefined,
): LiveCameraDescriptor {
  const unknown = (detail: string | null): LiveCameraDescriptor => ({
    token: 'UNKNOWN',
    live: false,
    label: 'Camera offline',
    detail,
    fps: null,
    backendLabel: null,
  });

  if (!camera) return unknown('Waiting for camera status');
  if (camera.environment === 'browser') {
    // The browser build has no engine process and therefore no camera bridge.
    // That is the intended design, not a hardware fault: report the simulator
    // explicitly instead of an "offline" camera.
    return {
      token: 'SIMULATED',
      live: false,
      label: 'Simulator',
      detail: 'Browser simulator — no hardware camera',
      fps: null,
      backendLabel: null,
    };
  }
  if (!camera.bridgeOnline) {
    return unknown(camera.lastError ?? `Camera bridge offline (${CAMERA_BRIDGE_ENDPOINT})`);
  }

  const backendLabel = CAMERA_BACKEND_LABELS[camera.backend] ?? null;

  switch (camera.status) {
    case 'CONNECTED': {
      const detail =
        [
          camera.backendName,
          camera.resolution ? `${camera.resolution[0]}×${camera.resolution[1]}` : null,
          camera.negotiatedFps ? `${camera.negotiatedFps.toFixed(0)} fps negotiated` : null,
        ]
          .filter(Boolean)
          .join(' · ') || null;
      return {
        token: 'CONNECTED',
        live: true,
        label: `Camera · ${backendLabel ?? 'None'}`,
        detail,
        fps: camera.fpsCapture,
        backendLabel,
      };
    }
    case 'ERROR':
      return {
        token: 'ERROR',
        live: true,
        label: 'Camera error',
        detail: camera.errorHint ?? camera.lastError,
        fps: null,
        backendLabel,
      };
    case 'SIMULATED':
      return {
        token: 'SIMULATED',
        live: true,
        label: 'Simulated',
        detail: null,
        fps: null,
        backendLabel,
      };
    case 'DISCONNECTED':
    default:
      return {
        token: 'DISCONNECTED',
        live: true,
        label: 'No camera',
        detail: camera.errorHint ?? camera.lastError,
        fps: null,
        backendLabel,
      };
  }
}

export interface LastFrameCamera {
  /** e.g. "Last frame 20:14:32 · camera CONNECTED" — always historical. */
  text: string;
  timestamp: number;
  cameraStatus: string | null;
}

function formatClock(ts: number): string {
  if (!Number.isFinite(ts) || ts <= 0) return '--:--:--';
  const d = new Date(ts * 1000);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

/**
 * The capture-time camera state attached to a telemetry frame, labelled so it
 * can never be mistaken for the live state. Returns null when no frame has
 * arrived yet.
 */
export function describeLastFrameCamera(
  frame: TelemetryFrame | null | undefined,
): LastFrameCamera | null {
  if (!frame) return null;
  const cameraStatus = typeof frame.camera_status === 'string' ? frame.camera_status : null;
  const clock = formatClock(frame.ts);
  return {
    text: cameraStatus ? `Last frame ${clock} · camera ${cameraStatus}` : `Last frame ${clock}`,
    timestamp: frame.ts,
    cameraStatus,
  };
}
