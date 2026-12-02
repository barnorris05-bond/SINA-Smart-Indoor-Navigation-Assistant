import type { TelemetryFrame } from '../types/notch';

const decisions = ['CONTINUE', 'SLOW_DOWN', 'MOVE_LEFT', 'MOVE_RIGHT', 'STOP'];
const provenances = ['MEASURED', 'SIMULATED', 'ESTIMATED', 'UNAVAILABLE'];
const regions = ['LEFT', 'CENTER', 'RIGHT'];
const scenarios = [
  'approaching_person',
  'corridor_clear',
  'crossing_chair',
  'mixed',
  'static_hazards',
  '__external__',
];
const depthProviders = ['mock', 'oak', 'monocular'];
const detectionProvenances = ['MODEL', 'HEURISTIC', 'SIMULATED', 'UNAVAILABLE'];
const riskLevels = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isOneOf(value: unknown, values: readonly string[]): boolean {
  return typeof value === 'string' && values.includes(value);
}

function isFiniteNumber(value: unknown, minimum?: number, maximum?: number): value is number {
  return typeof value === 'number' && Number.isFinite(value) &&
    (minimum === undefined || value >= minimum) &&
    (maximum === undefined || value <= maximum);
}

function isInteger(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value);
}

function isSafeInteger(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value);
}

function isObstacle(value: unknown): boolean {
  if (!isRecord(value) ||
      !(typeof value.id === 'string' || (typeof value.id === 'number' && Number.isFinite(value.id))) ||
      typeof value.label !== 'string' || value.label.trim() === '' ||
      !isOneOf(value.region, regions) ||
      !isFiniteNumber(value.closing_mps)) {
    return false;
  }

  if (value.distance_m !== undefined && !isFiniteNumber(value.distance_m, Number.MIN_VALUE)) return false;
  if (value.track_id !== undefined && !isSafeInteger(value.track_id)) return false;
  if (value.bbox !== undefined) {
    if (!Array.isArray(value.bbox) || value.bbox.length !== 4 ||
        !value.bbox.every(isInteger) ||
        value.bbox[0] > value.bbox[2] || value.bbox[1] > value.bbox[3]) return false;
  }
  if (value.ttc_s !== undefined && !isFiniteNumber(value.ttc_s, 0)) return false;
  if (value.risk_level !== undefined && !isOneOf(value.risk_level, riskLevels)) return false;
  if (value.distance_provenance !== undefined &&
      !isOneOf(value.distance_provenance, [...provenances, 'STALE'])) return false;
  if (value.detection_provenance !== undefined &&
      !isOneOf(value.detection_provenance, detectionProvenances)) return false;
  if (value.confidence !== undefined && !isFiniteNumber(value.confidence, 0, 1)) return false;
  if (value.class_id !== undefined && !isSafeInteger(value.class_id)) return false;
  if (value.frame_index !== undefined && !isSafeInteger(value.frame_index)) return false;
  if (value.frame_timestamp !== undefined && !isFiniteNumber(value.frame_timestamp, 0)) return false;
  return true;
}

export function isTelemetryFrame(value: unknown): value is TelemetryFrame {
  if (!isRecord(value) ||
      !isSafeInteger(value.seq) || value.seq < 0 ||
      !isFiniteNumber(value.ts, Number.MIN_VALUE) ||
      !isOneOf(value.scenario, scenarios) ||
      !isOneOf(value.depth_provider, depthProviders) ||
      !isOneOf(value.provenance, provenances) ||
      !(value.decision === null || isOneOf(value.decision, decisions)) ||
      typeof value.reason !== 'string' ||
      !isFiniteNumber(value.coverage, 0, 1) ||
      typeof value.audio_muted !== 'boolean' ||
      !Array.isArray(value.obstacles) || !value.obstacles.every(isObstacle)) {
    return false;
  }

  if (value.alert !== undefined && value.alert !== null && typeof value.alert !== 'string') return false;
  if (value.source_label !== undefined && value.source_label !== null &&
      typeof value.source_label !== 'string') return false;
  if (value.camera_provenance !== undefined &&
      !isOneOf(value.camera_provenance, ['REAL', 'SIMULATED'])) return false;
  if (value.detector_provenance !== undefined &&
      !isOneOf(value.detector_provenance, detectionProvenances)) return false;
  if (value.depth_provenance !== undefined &&
      !isOneOf(value.depth_provenance, provenances)) return false;
  if (value.tracking_provenance !== undefined &&
      !isOneOf(value.tracking_provenance, detectionProvenances)) return false;
  if (value.risk_provenance !== undefined &&
      !isOneOf(value.risk_provenance, [...detectionProvenances, 'ESTIMATED'])) return false;
  if (value.camera_status !== undefined &&
      !isOneOf(value.camera_status, ['CONNECTED', 'SIMULATED', 'UNAVAILABLE', 'STALE'])) return false;
  if (value.detection_status !== undefined &&
      !isOneOf(value.detection_status, ['ACTIVE', 'EMPTY', 'FILTERED', 'UNAVAILABLE', 'STALE'])) return false;
  if (value.model_status !== undefined &&
      !isOneOf(value.model_status, ['AVAILABLE', 'MISSING', 'INITIALIZATION_FAILED', 'UNAVAILABLE'])) return false;
  if (value.engine_status !== undefined &&
      !isOneOf(value.engine_status, ['STARTING', 'CONNECTED', 'RECONNECTING', 'DISCONNECTED', 'STOPPED', 'FATAL'])) return false;
  for (const key of ['fps', 'inference_ms', 'processing_ms', 'capture_to_processing_ms',
    'processing_fps'] as const) {
    if (value[key] !== undefined && !isFiniteNumber(value[key], 0)) return false;
  }
  for (const key of ['dropped_frames', 'queue_length'] as const) {
    if (value[key] !== undefined && (!isSafeInteger(value[key]) || value[key] < 0)) return false;
  }
  if (value.camera_source !== undefined && typeof value.camera_source !== 'string') return false;
  if (value.detector_model !== undefined && typeof value.detector_model !== 'string') return false;
  return true;
}

export function staleTelemetryFrame(frame: TelemetryFrame): TelemetryFrame {
  return {
    ...frame,
    provenance: 'STALE',
    decision: null,
    reason: 'Telemetry is stale; waiting for a fresh frame.',
    obstacles: [],
    alert: null,
    camera_status: frame.camera_status === 'CONNECTED' ? 'STALE' : frame.camera_status,
    detection_status:
      frame.detection_status && frame.detection_status !== 'UNAVAILABLE'
        ? 'STALE'
        : frame.detection_status,
  };
}
