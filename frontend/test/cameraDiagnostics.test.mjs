import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import {
  CAMERA_STATUS_STALE_AFTER_MS,
  describeLastFrameCamera,
  describeLiveCamera,
} from '../dist-electron/cameraDiagnostics.mjs';

const here = (relative) => fileURLToPath(new URL(relative, import.meta.url));

/** A bridge status message for a live USB camera. */
const connected = {
  status: 'CONNECTED',
  backend: 'usb',
  depthStatus: 'DEPTH_DISABLED',
  retryCount: 0,
  lastError: null,
  errorCode: null,
  errorHint: null,
  fpsCapture: 29.9,
  availableDevices: [0],
  backendName: 'CAP_MSMF',
  resolution: [640, 360],
  negotiatedFps: 30,
  bridgeOnline: true,
};

/** What useCameraStatus falls back to once the bridge goes quiet/gone. */
const bridgeDown = {
  status: 'DISCONNECTED',
  backend: 'none',
  depthStatus: 'DEPTH_DISABLED',
  retryCount: 0,
  lastError: 'Camera status stopped updating',
  errorCode: null,
  errorHint: null,
  fpsCapture: null,
  availableDevices: [],
  backendName: null,
  resolution: null,
  negotiatedFps: null,
  bridgeOnline: false,
};

const frame = {
  seq: 12,
  ts: 1_700_000_000,
  scenario: '__external__',
  depth_provider: 'mock',
  provenance: 'MEASURED',
  decision: 'CONTINUE',
  reason: 'corridor clear',
  coverage: 0.5,
  audio_muted: false,
  obstacles: [],
  camera_status: 'CONNECTED',
};

test('frames arriving from a connected camera report CONNECTED', () => {
  const live = describeLiveCamera(connected);
  assert.equal(live.token, 'CONNECTED');
  assert.equal(live.live, true);
  assert.equal(live.label, 'Camera · USB');
  assert.equal(live.fps, 29.9);
  assert.match(live.detail, /CAP_MSMF/);
});

test('an intentional camera stop reports DISCONNECTED', () => {
  const live = describeLiveCamera({
    ...connected,
    status: 'DISCONNECTED',
    backend: 'none',
    fpsCapture: null,
    backendName: null,
    resolution: null,
    negotiatedFps: null,
    lastError: 'Camera stopped by user',
  });
  assert.equal(live.token, 'DISCONNECTED');
  assert.equal(live.live, true);
  assert.equal(live.label, 'No camera');
});

test('a stale bridge cannot keep advertising CONNECTED', () => {
  // The last message said CONNECTED; the payload has since been aged out.
  const live = describeLiveCamera({
    ...connected,
    bridgeOnline: false,
    lastError: 'Camera status stopped updating',
  });
  assert.equal(live.token, 'UNKNOWN');
  assert.equal(live.live, false);
  assert.equal(live.detail, 'Camera status stopped updating');
});

test('no status at all is UNKNOWN rather than an invented camera state', () => {
  assert.equal(describeLiveCamera(null).token, 'UNKNOWN');
  assert.equal(describeLiveCamera(undefined).live, false);
});

test('camera error and simulated states keep their own honest tokens', () => {
  assert.equal(
    describeLiveCamera({ ...connected, status: 'ERROR', errorHint: 'access denied' }).token,
    'ERROR',
  );
  assert.equal(describeLiveCamera({ ...connected, status: 'SIMULATED' }).token, 'SIMULATED');
});

test('last-frame telemetry stays historical and never overrides the live state', () => {
  // Frame captured while connected; camera has since been stopped.
  const stopped = { ...connected, status: 'DISCONNECTED', backend: 'none', fpsCapture: null };
  const live = describeLiveCamera(stopped);
  const lastFrame = describeLastFrameCamera(frame);

  assert.equal(live.token, 'DISCONNECTED');
  assert.equal(lastFrame.cameraStatus, 'CONNECTED');
  assert.match(lastFrame.text, /^Last frame \d{2}:\d{2}:\d{2} · camera CONNECTED$/);
  assert.equal(describeLastFrameCamera(null), null);
});

test('restarting the camera restores CONNECTED only from a fresh status', () => {
  // Stop, silence, then a fresh status message after restart.
  assert.equal(describeLiveCamera({ ...connected, status: 'DISCONNECTED' }).token, 'DISCONNECTED');
  assert.equal(describeLiveCamera({ ...connected, bridgeOnline: false }).token, 'UNKNOWN');
  assert.equal(describeLiveCamera({ ...connected }).token, 'CONNECTED');
});

test('the chip and the expanded diagnostics cannot disagree about live status', async () => {
  // Both surfaces read describeLiveCamera; neither may fall back to the frame.
  const chip = await readFile(here('../src/components/CameraStatusIndicator.tsx'), 'utf8');
  const expanded = await readFile(here('../src/components/ExpandedPanel.tsx'), 'utf8');
  const hook = await readFile(here('../src/hooks/useCameraStatus.ts'), 'utf8');

  assert.ok(chip.includes('describeLiveCamera('));
  assert.ok(expanded.includes('describeLiveCamera('));
  assert.ok(!expanded.includes('frame.camera_status'));
  assert.ok(!chip.includes('frame.camera_status'));
});

test('the browser simulator reports SIMULATED, never a dead hardware bridge', () => {
  const browser = {
    ...bridgeDown,
    status: 'SIMULATED',
    environment: 'browser',
    lastError: null,
  };
  const live = describeLiveCamera(browser);
  assert.equal(live.token, 'SIMULATED');
  assert.equal(live.live, false);
  assert.equal(live.label, 'Simulator');
  assert.match(live.detail, /Browser simulator/);
});

test('a desktop bridge outage stays UNKNOWN and names the endpoint', () => {
  const live = describeLiveCamera({ ...bridgeDown, environment: 'desktop' });
  assert.equal(live.token, 'UNKNOWN');
  assert.equal(live.detail, 'Camera status stopped updating');
  assert.match(describeLiveCamera({ ...bridgeDown, lastError: null }).detail, /127\.0\.0\.1:8766/);
});

test('browser mode suppresses the hardware banner and the pill alert dot', async () => {
  const banner = await readFile(here('../src/components/CameraPermissionBanner.tsx'), 'utf8');
  const notch = await readFile(here('../src/components/Notch.tsx'), 'utf8');
  const hook = await readFile(here('../src/hooks/useCameraStatus.ts'), 'utf8');
  const app = await readFile(here('../src/App.tsx'), 'utf8');

  assert.ok(/camera\.environment === 'browser'\) return null;/.test(banner));
  assert.ok(/camera\.environment !== 'browser'/.test(notch));
  assert.ok(hook.includes('enabled = true'));
  assert.ok(/if \(!enabled\) \{/.test(hook));
  assert.ok(/useCameraStatus\(\{ enabled: isElectron \}\)/.test(app));

  // No socket may be created before the disabled guard returns, so browser
  // mode cannot attempt a connection to 127.0.0.1:8766 at all.
  const guardAt = hook.indexOf('if (!enabled) {');
  const socketAt = hook.indexOf('new WebSocket(');
  assert.ok(guardAt > 0 && socketAt > guardAt, 'socket created before the disabled guard');

  // retry() must return before the reset POST while disabled.
  const retryAt = hook.indexOf('const retry = useCallback');
  const guardInRetryAt = hook.indexOf('if (!enabled) return;', retryAt);
  const fetchAt = hook.indexOf('/camera/reset', retryAt);
  assert.ok(
    guardInRetryAt > retryAt && fetchAt > guardInRetryAt,
    'retry can POST /camera/reset while disabled',
  );

  // Enabling later (Electron preload ready after a render) must re-run the
  // effect, so hardware monitoring can never stay off by accident.
  assert.ok(hook.includes('}, [enabled]);'));
});

test('the staleness policy is shared with the camera status hook', async () => {
  const hook = await readFile(here('../src/hooks/useCameraStatus.ts'), 'utf8');
  assert.equal(CAMERA_STATUS_STALE_AFTER_MS, 4000);
  assert.ok(hook.includes('CAMERA_STATUS_STALE_AFTER_MS'));
  assert.ok(!/const STALE_AFTER_MS = \d+/.test(hook));
});
