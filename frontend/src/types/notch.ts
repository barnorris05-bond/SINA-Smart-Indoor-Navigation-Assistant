// ---- Notch UI states (kept compatible with VoiceOrb / notch.css) ----
// idle          : collapsed pill
// activating    : wake morph (idle -> listening)
// listening     : expanded, monitoring live/demo telemetry
// emergency_stop: decision === STOP (auto-expands, red styling)
export type NotchState = 'idle' | 'activating' | 'listening' | 'emergency_stop';

// ---- SINA telemetry contract (mirrors app/telemetry_bridge.py) ----
export type Decision = 'CONTINUE' | 'SLOW_DOWN' | 'MOVE_LEFT' | 'MOVE_RIGHT' | 'STOP';
export type Provenance = 'MEASURED' | 'SIMULATED' | 'ESTIMATED' | 'UNAVAILABLE' | 'STALE';
export type Region = 'LEFT' | 'CENTER' | 'RIGHT';
export type Scenario =
  | 'approaching_person'
  | 'corridor_clear'
  | 'crossing_chair'
  | 'mixed'
  | 'static_hazards'
  | '__external__';
export type DepthProvider = 'mock' | 'oak' | 'monocular';

export const SCENARIOS: Scenario[] = [
  'approaching_person',
  'corridor_clear',
  'crossing_chair',
  'mixed',
  'static_hazards',
];

export interface Obstacle {
  id: number | string;
  label: string;
  region: Region;
  distance_m?: number; // fused distance, omitted when unavailable
  closing_mps: number; // >0 means approaching
  track_id?: number;
  bbox?: [number, number, number, number];
  ttc_s?: number;
  risk_level?: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  distance_provenance?: 'MEASURED' | 'ESTIMATED' | 'SIMULATED' | 'UNAVAILABLE' | 'STALE';
  detection_provenance?: 'MODEL' | 'HEURISTIC' | 'SIMULATED' | 'UNAVAILABLE';
  confidence?: number;
  class_id?: number;
  frame_index?: number;
  frame_timestamp?: number;
}

export interface TelemetryFrame {
  seq: number;
  ts: number; // unix seconds
  scenario: Scenario;
  depth_provider: DepthProvider;
  provenance: Provenance; // never STALE from backend; STALE is derived client-side
  decision: Decision | null;
  reason: string;
  coverage: number; // 0..1 valid-depth fraction
  audio_muted: boolean;
  obstacles: Obstacle[];
  alert?: string | null; // text spoken (TTS) on this frame, if any
  source_label?: string | null; // set when scenario === '__external__'
  camera_provenance?: 'REAL' | 'SIMULATED';
  detector_provenance?: 'MODEL' | 'HEURISTIC' | 'SIMULATED' | 'UNAVAILABLE';
  depth_provenance?: 'MEASURED' | 'ESTIMATED' | 'SIMULATED' | 'UNAVAILABLE';
  tracking_provenance?: 'MODEL' | 'HEURISTIC' | 'SIMULATED' | 'UNAVAILABLE';
  risk_provenance?: 'MODEL' | 'HEURISTIC' | 'ESTIMATED' | 'SIMULATED' | 'UNAVAILABLE';
  camera_status?: 'CONNECTED' | 'SIMULATED' | 'UNAVAILABLE' | 'STALE';
  detection_status?: 'ACTIVE' | 'EMPTY' | 'FILTERED' | 'UNAVAILABLE' | 'STALE';
  model_status?: 'AVAILABLE' | 'MISSING' | 'INITIALIZATION_FAILED' | 'UNAVAILABLE';
  engine_status?: 'STARTING' | 'CONNECTED' | 'RECONNECTING' | 'DISCONNECTED' | 'STOPPED' | 'FATAL';
  fps?: number;
  camera_source?: string;
  detector_model?: string;
  inference_ms?: number;
  processing_ms?: number;
  capture_to_processing_ms?: number;
  processing_fps?: number;
  dropped_frames?: number;
  queue_length?: number;
}

export interface Controls {
  scenario: Scenario;
  depth_provider: DepthProvider;
  audio_muted: boolean;
}

export interface AlertEntry {
  id: number;
  ts: number;
  text: string;
  decision: Decision | null;
}

export type LinkMode = 'connecting' | 'live' | 'demo' | 'stale';

export interface NotchDiagnostics {
  state: NotchState;
  linkMode: LinkMode;
  endpoint: string;
  reducedMotion: boolean;
  lastSeq: number | null;
  frameAgeMs: number | null;
}

// ---- Electron bridge (unchanged from reference) ----
export interface DisplayBounds {
  x: number;
  y: number;
  width: number;
  height: number;
}

export type EngineState = 'stopped' | 'starting' | 'healthy' | 'degraded' | 'crashed' | 'stopping';

export interface EngineStatus {
  state: EngineState;
  pid: number | null;
  port: number;
  token: string | null;
  uptimeSeconds: number;
  lastError: string | null;
  isExternal: boolean;
}

export interface SinaDesktopConfig {
  telemetryPort: number;
  autoStartEngine: boolean;
  inputSource: 'synthetic' | 'webcam' | 'camera';
  webcamIndex: string;
  scenario: string;
  depthProvider: 'mock' | 'oak' | 'monocular';
  detector?: 'auto' | 'onnx' | 'yolo' | 'motion' | 'none';
  audioMuted: boolean;
  clickThroughOnIdle: boolean;
  alwaysOnTop: boolean;
  savedWindowPos: { x: number; y: number } | null;
}

export interface ElectronAPI {
  resizeWindow: (width: number, height: number, animated?: boolean) => Promise<void>;
  setIgnoreMouseEvents: (ignore: boolean, forward?: boolean) => Promise<void>;
  enterContextSelectionMode: () => Promise<void>;
  exitContextSelectionMode: () => Promise<void>;
  enterWakeOverlay: () => Promise<void>;
  exitWakeOverlay: () => Promise<void>;
  closeApp: () => Promise<void>;
  minimizeApp?: () => Promise<void>;
  recenterWindow?: () => Promise<void>;
  onStateTrigger: (callback: (action: string) => void) => () => void;
  getDisplayBounds: () => Promise<DisplayBounds>;
  openUrl: (url: string) => Promise<{ success: boolean; url?: string; error?: string }>;
  /** Opens the Windows camera privacy page (fixed destination). */
  openCameraSettings?: () => Promise<{ success: boolean; error?: string }>;
  engine: {
    getStatus: () => Promise<EngineStatus>;
    start: () => Promise<EngineStatus>;
    stop: () => Promise<void>;
    restart: () => Promise<EngineStatus>;
    onStatusChange: (callback: (status: EngineStatus) => void) => () => void;
  };
  config: {
    get: () => Promise<SinaDesktopConfig>;
    set: (patch: Partial<SinaDesktopConfig>) => Promise<SinaDesktopConfig>;
    reset: () => Promise<SinaDesktopConfig>;
  };
}

declare global {
  interface Window {
    electronAPI?: ElectronAPI;
  }
}
