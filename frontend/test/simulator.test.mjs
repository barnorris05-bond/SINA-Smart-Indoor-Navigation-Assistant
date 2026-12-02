import assert from 'node:assert/strict';
import test from 'node:test';
import { createSimulator } from '../dist-electron/simulator.mjs';

const controls = (depth_provider = 'mock', scenario = 'static_hazards') => ({
  depth_provider,
  scenario,
  audio_muted: false,
});

test('mock and monocular scenarios mark generated depth and obstacles as simulated', () => {
  for (const provider of ['mock', 'monocular']) {
    const frame = createSimulator().next(controls(provider));

    assert.equal(frame.depth_provider, provider);
    assert.equal(frame.provenance, 'SIMULATED');
    assert.equal(frame.depth_provenance, 'SIMULATED');
    assert.equal(frame.detector_provenance, 'SIMULATED');
    assert.equal(frame.camera_status, 'SIMULATED');
    assert.ok(frame.obstacles.length > 0);
    assert.ok(frame.obstacles.every((obstacle) => obstacle.distance_provenance === 'SIMULATED'));
  }
});

test('OAK-D in the browser demo reports unavailable data without synthetic obstacles', () => {
  const frame = createSimulator().next(controls('oak'));

  assert.equal(frame.provenance, 'UNAVAILABLE');
  assert.equal(frame.depth_provenance, 'UNAVAILABLE');
  assert.equal(frame.decision, null);
  assert.equal(frame.coverage, 0);
  assert.equal(frame.camera_status, 'UNAVAILABLE');
  assert.equal(frame.detection_status, 'UNAVAILABLE');
  assert.deepEqual(frame.obstacles, []);
  assert.match(frame.reason, /unavailable in the browser simulator/);
  assert.match(frame.alert, /OAK-D depth is unavailable in the browser simulator/);
});

test('reset starts a fresh alert sequence after a demo selection change', () => {
  const simulator = createSimulator();

  assert.ok(simulator.next(controls()).alert);
  assert.equal(simulator.next(controls()).alert, null);
  simulator.reset();
  assert.ok(simulator.next(controls()).alert);
});

test('diagnostic profiles cover perception and service failure states without fake measurements', () => {
  const simulator = createSimulator();
  const frameFor = (profile) => simulator.next(controls('mock', 'static_hazards'), profile);

  const unavailable = frameFor('camera_unavailable');
  assert.equal(unavailable.camera_status, 'UNAVAILABLE');
  assert.equal(unavailable.decision, null);
  assert.deepEqual(unavailable.obstacles, []);

  const disconnected = frameFor('camera_disconnected');
  assert.equal(disconnected.camera_status, 'STALE');
  assert.deepEqual(disconnected.obstacles, []);

  const stale = frameFor('stale_perception');
  assert.equal(stale.provenance, 'STALE');
  assert.deepEqual(stale.obstacles, []);
  assert.equal(stale.decision, null);

  const fixture = frameFor('fixture_detection');
  assert.equal(fixture.detector_provenance, 'SIMULATED');
  assert.equal(fixture.obstacles[0].detection_provenance, 'SIMULATED');
  assert.equal(fixture.obstacles[0].distance_m, undefined);

  const empty = frameFor('empty_detector');
  assert.equal(empty.detection_status, 'EMPTY');
  assert.equal(empty.decision, null);
  assert.deepEqual(empty.obstacles, []);

  const lowConfidence = frameFor('low_confidence');
  assert.equal(lowConfidence.detection_status, 'FILTERED');
  assert.equal(lowConfidence.decision, 'SLOW_DOWN');

  const monocular = frameFor('monocular_sample');
  assert.equal(monocular.depth_provider, 'monocular');
  assert.equal(monocular.depth_provenance, 'SIMULATED');
  assert.ok(monocular.obstacles.every((obstacle) =>
    obstacle.distance_provenance === 'SIMULATED'));

  const stereo = frameFor('stereo_unavailable');
  assert.equal(stereo.depth_provider, 'oak');
  assert.equal(stereo.depth_provenance, 'UNAVAILABLE');
  assert.deepEqual(stereo.obstacles, []);

  assert.equal(frameFor('simulated_distance').provenance, 'SIMULATED');
  assert.equal(frameFor('engine_disconnected').engine_status, 'DISCONNECTED');

  const recovery = createSimulator();
  const recoveryControls = controls('mock', 'static_hazards');
  assert.equal(recovery.next(recoveryControls, 'telemetry_recovery').engine_status, 'RECONNECTING');
  recovery.next(recoveryControls, 'telemetry_recovery');
  recovery.next(recoveryControls, 'telemetry_recovery');
  assert.equal(recovery.next(recoveryControls, 'telemetry_recovery').engine_status, 'CONNECTED');

  const missing = frameFor('model_missing');
  assert.equal(missing.model_status, 'MISSING');
  assert.equal(missing.detector_provenance, 'UNAVAILABLE');
  assert.deepEqual(missing.obstacles, []);

  const failed = frameFor('model_init_failure');
  assert.equal(failed.model_status, 'INITIALIZATION_FAILED');
  assert.equal(failed.engine_status, 'FATAL');
  assert.deepEqual(failed.obstacles, []);
});
