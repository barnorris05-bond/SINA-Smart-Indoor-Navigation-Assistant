import type { Controls, Decision, Obstacle, Region, TelemetryFrame } from '../types/notch';
import { staleTelemetryFrame } from './telemetryState';

// Standalone demo generator. Looks plausible, makes no claim to match SINA's real
// decision thresholds -- the Python pipeline is the source of truth in live mode.

const CYCLE_S = 12;

export const SIMULATOR_PROFILES = [
  { id: 'normal', label: 'Normal synthetic RGB' },
  { id: 'camera_unavailable', label: 'Camera unavailable' },
  { id: 'camera_disconnected', label: 'Camera disconnected' },
  { id: 'stale_perception', label: 'Stale perception' },
  { id: 'fixture_detection', label: 'Detection fixture' },
  { id: 'empty_detector', label: 'Empty detector output' },
  { id: 'low_confidence', label: 'Low-confidence output' },
  { id: 'monocular_sample', label: 'Monocular sample (simulated)' },
  { id: 'stereo_unavailable', label: 'Stereo depth unavailable' },
  { id: 'simulated_distance', label: 'Simulated distance' },
  { id: 'engine_disconnected', label: 'Engine disconnected' },
  { id: 'telemetry_recovery', label: 'Telemetry recovery' },
  { id: 'model_missing', label: 'Model missing' },
  { id: 'model_init_failure', label: 'Model initialization failure' },
] as const;

export type SimulatorProfile = typeof SIMULATOR_PROFILES[number]['id'];

function scenarioObstacles(scenario: Controls['scenario'], t: number): Obstacle[] {
  const p = t % CYCLE_S;
  switch (scenario) {
    case 'corridor_clear':
      return [];
    case 'approaching_person': {
      const d = Math.max(0.6, 5.0 - p * 0.45);
      return [{ id: 1, label: 'person', region: 'CENTER', distance_m: d, closing_mps: 0.45 }];
    }
    case 'crossing_chair': {
      const x = p / CYCLE_S; // 0..1, right -> left
      const region: Region = x < 0.33 ? 'RIGHT' : x < 0.66 ? 'CENTER' : 'LEFT';
      return [{ id: 2, label: 'chair', region, distance_m: 2.2 + 0.3 * Math.sin(p), closing_mps: 0.1 }];
    }
    case 'static_hazards':
      return [
        { id: 3, label: 'pole', region: 'LEFT', distance_m: 1.8, closing_mps: 0 },
        { id: 6, label: 'table', region: 'CENTER', distance_m: 2.6, closing_mps: 0 },
        { id: 4, label: 'box', region: 'RIGHT', distance_m: 2.4, closing_mps: 0 },
      ];
    case 'mixed': {
      const d = Math.max(0.8, 5.0 - p * 0.4);
      return [
        { id: 1, label: 'person', region: 'CENTER', distance_m: d, closing_mps: 0.4 },
        { id: 5, label: 'chair', region: 'LEFT', distance_m: 1.6, closing_mps: 0 },
        { id: 4, label: 'box', region: 'RIGHT', distance_m: 3.5, closing_mps: 0 },
      ];
    }
    default:
      return [];
  }
}

function nearest(obs: Obstacle[], region: Region): number {
  const ds = obs
    .filter((o) => o.region === region)
    .map((o) => o.distance_m)
    .filter((distance): distance is number =>
      typeof distance === 'number' && Number.isFinite(distance));
  return ds.length ? Math.min(...ds) : Infinity;
}

function decide(obs: Obstacle[]): { decision: Decision; reason: string } {
  const c = nearest(obs, 'CENTER');
  const l = nearest(obs, 'LEFT');
  const r = nearest(obs, 'RIGHT');
  const centerObs = obs.find((o) => o.region === 'CENTER' && o.distance_m === c);
  const what = centerObs?.label ?? 'obstacle';
  if (c < 1.0) return { decision: 'STOP', reason: `${what} ${c.toFixed(1)} m ahead` };
  if (c < 2.0) {
    if (l > 2.0 && l >= r) return { decision: 'MOVE_LEFT', reason: `${what} ahead, left side clear` };
    if (r > 2.0) return { decision: 'MOVE_RIGHT', reason: `${what} ahead, right side clear` };
    return { decision: 'SLOW_DOWN', reason: `${what} ${c.toFixed(1)} m ahead, no clear side` };
  }
  if (c < 3.0) return { decision: 'SLOW_DOWN', reason: `${what} approaching (${c.toFixed(1)} m)` };
  return { decision: 'CONTINUE', reason: obs.length ? 'Path ahead clear' : 'Corridor clear' };
}

function speak(decision: Decision, reason: string): string {
  switch (decision) {
    case 'STOP': return `Stop. ${reason}.`;
    case 'SLOW_DOWN': return `Slow down. ${reason}.`;
    case 'MOVE_LEFT': return 'Move left.';
    case 'MOVE_RIGHT': return 'Move right.';
    default: return '';
  }
}

export function createSimulator() {
  const start = Date.now();
  let seq = 0;
  let profileTick = 0;
  let prev: Decision | 'UNAVAILABLE' | null = null;

  return {
    reset() {
      prev = null;
      profileTick = 0;
    },

    next(controls: Controls, profile: SimulatorProfile = 'normal'): TelemetryFrame {
      const t = (Date.now() - start) / 1000;
      seq += 1;
      profileTick += 1;

      const unavailable = (
        reason: string,
        cameraStatus: 'UNAVAILABLE' | 'STALE' = 'UNAVAILABLE',
      ): TelemetryFrame => ({
        seq, ts: Date.now() / 1000, scenario: controls.scenario,
        depth_provider: controls.depth_provider,
        provenance: cameraStatus === 'STALE' ? 'STALE' : 'UNAVAILABLE',
        decision: null,
        reason,
        coverage: 0,
        audio_muted: controls.audio_muted,
        obstacles: [],
        camera_provenance: 'SIMULATED',
        camera_status: cameraStatus,
        detector_provenance: 'UNAVAILABLE',
        detection_status: cameraStatus === 'STALE' ? 'STALE' : 'UNAVAILABLE',
        depth_provenance: 'UNAVAILABLE',
      });
      const finish = (frame: TelemetryFrame): TelemetryFrame => {
        if (frame.provenance === 'STALE') return frame;
        if (frame.provenance === 'UNAVAILABLE') {
          const alertText = frame.depth_provider === 'oak'
            ? 'OAK-D depth is unavailable in the browser simulator.'
            : frame.reason;
          const alert = prev !== 'UNAVAILABLE' && !controls.audio_muted
            ? alertText
            : null;
          prev = 'UNAVAILABLE';
          return { ...frame, alert };
        }
        const changed = frame.decision !== prev;
        prev = frame.decision;
        const text = changed && frame.decision
          ? speak(frame.decision, frame.reason)
          : null;
        return { ...frame, alert: text && !controls.audio_muted ? text : null };
      };

      if (profile === 'camera_unavailable') {
        return finish(unavailable('Camera unavailable in this simulated test profile.'));
      }
      if (profile === 'camera_disconnected') {
        return finish(unavailable('Camera disconnected; waiting for a fresh frame.', 'STALE'));
      }
      if (profile === 'stale_perception') {
        const fresh = createScenarioFrame(controls, seq, t);
        return staleTelemetryFrame(fresh);
      }
      if (profile === 'fixture_detection') {
        const frame = createScenarioFrame(controls, seq, t);
        return {
          ...frame,
          reason: 'Synthetic detector fixture; not a camera or model result.',
          obstacles: [{
            id: 'fixture-1',
            label: 'fixture obstacle',
            region: 'CENTER',
            confidence: 0.82,
            closing_mps: 0,
            detection_provenance: 'SIMULATED',
            distance_provenance: 'UNAVAILABLE',
          }],
          decision: null,
          detector_model: 'simulated fixture',
          detector_provenance: 'SIMULATED',
          detection_status: 'ACTIVE',
        };
      }
      if (profile === 'empty_detector') {
        return {
          ...createScenarioFrame(controls, seq, t),
          reason: 'Empty simulated detector fixture; this is not a clear-path finding.',
          decision: null,
          obstacles: [],
          detector_model: 'simulated fixture',
          detector_provenance: 'SIMULATED',
          detection_status: 'EMPTY',
        };
      }
      if (profile === 'low_confidence') {
        return {
          ...createScenarioFrame(controls, seq, t),
          reason: 'Low-confidence simulated detection was filtered; no navigation assessment.',
          decision: 'SLOW_DOWN',
          obstacles: [],
          detector_model: 'simulated fixture',
          detector_provenance: 'SIMULATED',
          detection_status: 'FILTERED',
        };
      }
      if (profile === 'stereo_unavailable') {
        return finish({
          ...unavailable(
            'OAK-D depth is unavailable in the browser simulator; no camera is connected.',
          ),
          depth_provider: 'oak',
        });
      }
      if (profile === 'model_missing' || profile === 'model_init_failure') {
        return finish({
          ...unavailable(
            profile === 'model_missing'
              ? 'Simulated model-unavailable state; install authorized weights locally.'
              : 'Simulated model initialization failure; no detector data is valid.',
          ),
          model_status: profile === 'model_missing' ? 'MISSING' : 'INITIALIZATION_FAILED',
          engine_status: 'FATAL',
        });
      }
      if (profile === 'telemetry_recovery' && profileTick % 5 <= 2) {
        return {
          ...staleTelemetryFrame(createScenarioFrame(controls, seq, t)),
          engine_status: 'RECONNECTING',
        };
      }

      const provider: Controls = profile === 'monocular_sample'
        ? { ...controls, depth_provider: 'monocular' }
        : profile !== 'normal'
          ? { ...controls, depth_provider: 'mock' }
          : controls;
      if (provider.depth_provider === 'oak') {
        return finish({
          ...unavailable(
            'OAK-D depth is unavailable in the browser simulator; no camera is connected.',
          ),
          depth_provider: 'oak',
        });
      }
      const frame = createScenarioFrame(provider, seq, t);
      if (profile === 'telemetry_recovery') {
        return finish({ ...frame, engine_status: 'CONNECTED' });
      }
      if (profile === 'engine_disconnected') {
        return finish({ ...frame, engine_status: 'DISCONNECTED' });
      }
      return finish(frame);
    },
  };
}

function createScenarioFrame(controls: Controls, seq: number, t: number): TelemetryFrame {
  const obstacles = scenarioObstacles(controls.scenario, t).flatMap((o) => {
    if (typeof o.distance_m !== 'number' || !Number.isFinite(o.distance_m)) return [];
    return [{
      ...o,
      distance_m: Math.round(o.distance_m * 100) / 100,
      distance_provenance: 'SIMULATED' as const,
      detection_provenance: 'SIMULATED' as const,
      confidence: 0.9,
    }];
  });
  const { decision, reason } = decide(obstacles);
  return {
    seq, ts: Date.now() / 1000, scenario: controls.scenario,
    depth_provider: controls.depth_provider,
    provenance: 'SIMULATED',
    decision, reason,
    coverage: controls.depth_provider === 'monocular'
      ? (0.85 + 0.05 * Math.sin(t))
      : (0.9 + 0.05 * Math.sin(t)),
    audio_muted: controls.audio_muted,
    obstacles,
    alert: null,
    camera_provenance: 'SIMULATED',
    camera_status: 'SIMULATED',
    detector_provenance: 'SIMULATED',
    detection_status: obstacles.length ? 'ACTIVE' : 'EMPTY',
    depth_provenance: 'SIMULATED',
    tracking_provenance: 'SIMULATED',
    risk_provenance: 'SIMULATED',
  };
}
