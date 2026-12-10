/**
 * frontend/src/types/camera.ts
 *
 * TypeScript types for camera subsystem state, status, and IPC bridge protocol.
 */

export type CameraStatus =
  | 'CONNECTED'
  | 'DISCONNECTED'
  | 'ERROR'
  | 'SIMULATED';

export type CameraBackend = 'oak' | 'usb' | 'none';

export type DepthStatus =
  | 'DEPTH_AVAILABLE'
  | 'DEPTH_OK'
  | 'DEPTH_DISABLED'
  | 'DEPTH_UNAVAILABLE'
  | 'DEPTH_STALE'
  | 'DEPTH_WARMING_UP';

/**
 * Failure codes the Python camera layer reports. Kept alongside `string` so an
 * unknown future code still renders instead of breaking the UI.
 */
export type CameraErrorCode =
  | 'DEVICE_NOT_FOUND'
  | 'DEVICE_BUSY'
  | 'PERMISSION_DENIED'
  | 'DRIVER_ERROR'
  | 'UNSUPPORTED_RESOLUTION'
  | 'DEVICE_UNAVAILABLE'
  | 'CV2_MISSING'
  | 'UNKNOWN_ERROR';

export interface CameraState {
  /** Camera subsystem state as reported by the engine. */
  status: CameraStatus;
  backend: CameraBackend;
  depthStatus: DepthStatus;
  retryCount: number;
  lastError: string | null;
  errorCode: CameraErrorCode | string | null;
  errorHint: string | null;
  fpsCapture: number | null;
  availableDevices: number[];
  /** Capture backend that actually delivered frames (e.g. CAP_MSMF). */
  backendName: string | null;
  /** Negotiated capture resolution [width, height], when connected. */
  resolution: [number, number] | null;
  /** Frame rate the driver reported for the active stream. */
  negotiatedFps: number | null;
  /**
   * False when the camera IPC bridge is unreachable or has gone quiet.
   * A status is only shown as live while this is true: a dead bridge must
   * never leave "CONNECTED" on screen.
   */
  bridgeOnline: boolean;
  /**
   * Where the HUD is running. The browser simulator has no engine process, so
   * it must not treat a missing bridge as a hardware failure. Absent means
   * `desktop`, which is what every engine-reported status implies.
   */
  environment?: 'desktop' | 'browser';
}

export interface CameraPermissionState {
  granted: boolean;
  message: string | null;
  canRetry: boolean;
}

// Camera bridge API responses
export interface CameraApiResponse {
  success: boolean;
  status?: CameraStatus;
  error?: string;
}

// WebSocket frame message (binary JPEG)
export type FrameMessage = Blob;

// WebSocket detection message
export interface DetectionMessage {
  id: number;
  label: string;
  region: 'LEFT' | 'CENTER' | 'RIGHT';
  closing_mps: number;
  confidence: number;
  distance_m?: number;
  bbox?: [number, number, number, number];
  ttc_s?: number;
  risk_level?: string;
}

// WebSocket status message
export type StatusMessage = CameraState;
