import assert from 'node:assert/strict';
import test from 'node:test';
import { isTelemetryFrame, staleTelemetryFrame } from '../dist-electron/telemetryState.mjs';

const frame = {
  seq: 3,
  ts: 1,
  scenario: 'approaching_person',
  depth_provider: 'mock',
  provenance: 'SIMULATED',
  decision: 'STOP',
  reason: 'person ahead',
  coverage: 0.9,
  audio_muted: false,
  obstacles: [{ id: 1, label: 'person', region: 'CENTER', distance_m: 0.8, closing_mps: 0 }],
  alert: 'Stop.',
  camera_status: 'CONNECTED',
  detection_status: 'ACTIVE',
};

test('stale telemetry withdraws the decision, alert, and frame-associated detections', () => {
  const stale = staleTelemetryFrame(frame);

  assert.equal(stale.provenance, 'STALE');
  assert.equal(stale.decision, null);
  assert.deepEqual(stale.obstacles, []);
  assert.equal(stale.alert, null);
  assert.equal(stale.camera_status, 'STALE');
  assert.equal(stale.detection_status, 'STALE');
  assert.equal(frame.obstacles.length, 1);
});

test('telemetry contract accepts valid frames and rejects malformed wire data', () => {
  assert.equal(isTelemetryFrame(frame), true);
  assert.equal(isTelemetryFrame({ ...frame, coverage: 1.2 }), false);
  assert.equal(isTelemetryFrame({ ...frame, obstacles: [{ ...frame.obstacles[0], distance_m: NaN }] }), false);
  assert.equal(isTelemetryFrame({ ...frame, decision: 'WALK' }), false);
  assert.equal(isTelemetryFrame({ ...frame, seq: '3' }), false);
});

test('stale frames preserve explicitly unavailable camera and detector states', () => {
  const stale = staleTelemetryFrame({
    ...frame,
    camera_status: 'UNAVAILABLE',
    detection_status: 'UNAVAILABLE',
  });

  assert.equal(stale.camera_status, 'UNAVAILABLE');
  assert.equal(stale.detection_status, 'UNAVAILABLE');
});
