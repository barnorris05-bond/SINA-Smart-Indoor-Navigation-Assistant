import type { Controls, Decision, Obstacle, Region, TelemetryFrame } from '../types/notch';

// Standalone demo generator. Looks plausible, makes no claim to match SINA's real
// decision thresholds -- the Python pipeline is the source of truth in live mode.

const CYCLE_S = 12;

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
  const ds = obs.filter((o) => o.region === region).map((o) => o.distance_m);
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
  let prev: Decision = 'CONTINUE';

  return {
    next(controls: Controls): TelemetryFrame {
      const t = (Date.now() - start) / 1000;
      seq += 1;

      if (controls.depth_provider === 'oak') {
        // No camera in demo mode: show the fail-safe path of the UI.
        const decision: Decision = 'SLOW_DOWN';
        const alert = prev !== decision && !controls.audio_muted ? 'Depth unavailable. Slow down.' : null;
        prev = decision;
        return {
          seq, ts: Date.now() / 1000, scenario: controls.scenario, depth_provider: 'oak',
          provenance: 'UNAVAILABLE', decision, reason: 'No depth data from OAK-D (demo)',
          coverage: 0, audio_muted: controls.audio_muted, obstacles: [], alert,
        };
      }

      const obstacles = scenarioObstacles(controls.scenario, t).map((o) => ({
        ...o,
        distance_m: Math.round(o.distance_m * 100) / 100,
      }));
      const { decision, reason } = decide(obstacles);
      const changed = decision !== prev;
      prev = decision;
      const text = changed ? speak(decision, reason) : '';
      const isMonocular = controls.depth_provider === 'monocular';
      return {
        seq, ts: Date.now() / 1000, scenario: controls.scenario,
        depth_provider: isMonocular ? 'monocular' : 'mock',
        provenance: isMonocular ? 'ESTIMATED' : 'SIMULATED',
        decision, reason,
        coverage: isMonocular ? (0.85 + 0.05 * Math.sin(t)) : (0.9 + 0.05 * Math.sin(t)),
        audio_muted: controls.audio_muted, obstacles,
        alert: text && !controls.audio_muted ? text : null,
      };
    },
  };
}
