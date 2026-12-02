import assert from 'node:assert/strict';
import test from 'node:test';
import { getBaseUrl, getTelemetryUrl, shouldAutoConnect } from '../dist-electron/backendApi.mjs';

function setLocation(hostname, search = '') {
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: {
      location: { hostname, protocol: 'https:', search },
      localStorage: { getItem: () => null },
    },
  });
}

test('public origins use the browser simulator instead of probing loopback', () => {
  setLocation('sina.example');

  assert.equal(shouldAutoConnect(), false);
  assert.equal(getTelemetryUrl(), 'http://127.0.0.1:8765/telemetry');
});

test('an explicit bridge URL opts into live telemetry', () => {
  setLocation('sina.example', '?bridge=http%3A%2F%2F192.168.1.20%3A9000');

  assert.equal(shouldAutoConnect(), true);
  assert.equal(getBaseUrl(), 'http://192.168.1.20:9000');
});

test('loopback development origins keep their automatic bridge connection', () => {
  setLocation('localhost');

  assert.equal(shouldAutoConnect(), true);
});
