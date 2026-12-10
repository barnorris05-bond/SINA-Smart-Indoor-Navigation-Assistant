import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';

const [executable, localAppData, requestedTelemetryPort] = process.argv.slice(2);
assert.ok(executable && localAppData && requestedTelemetryPort, 'Usage: node packagedSmoke.mjs <exe> <local-app-data> <telemetry-port>');
assert.ok(fs.existsSync(executable), `Executable not found: ${executable}`);

const appDataDir = path.join(localAppData, 'SINA-Notch');
const configPath = path.join(appDataDir, 'sina-config.json');
fs.mkdirSync(appDataDir, { recursive: true });
if (!fs.existsSync(configPath)) {
  fs.writeFileSync(configPath, JSON.stringify({
    configVersion: 1,
    telemetryPort: Number(requestedTelemetryPort),
    autoStartEngine: true,
    inputSource: 'synthetic',
    webcamIndex: '0',
    scenario: 'approaching_person',
    depthProvider: 'mock',
    detector: 'auto',
    audioMuted: true,
    clickThroughOnIdle: false,
    alwaysOnTop: true,
    savedWindowPos: null,
  }, null, 2));
}

// A fixed port derived from this process's pid collided once with an older
// SINA build that was still running and listening on the same port. The smoke
// test then drove that foreign instance, so its assertions described the wrong
// app. Take the first free port and verify the debug owner below.
async function findFreeDebugPort(start) {
  for (let port = start; port < start + 200; port += 1) {
    const free = await new Promise((resolve) => {
      const server = net.createServer();
      server.once('error', () => resolve(false));
      server.once('listening', () => server.close(() => resolve(true)));
      server.listen(port, '127.0.0.1');
    });
    if (free) return port;
  }
  throw new Error(`No free remote-debugging port near ${start}`);
}

const appVersion = JSON.parse(
  fs.readFileSync(path.join(import.meta.dirname, '..', 'package.json'), 'utf8')
).version;
// Electron's default user agent embeds `<app name>/<app version>`.
const expectedAgent = `SINANotch/${appVersion}`;
const debugPort = await findFreeDebugPort(42000 + (process.pid % 10000));
const appProcess = spawn(executable, [
  `--remote-debugging-port=${debugPort}`,
  '--remote-debugging-address=127.0.0.1',
], {
  cwd: path.dirname(executable),
  env: { ...process.env, LOCALAPPDATA: localAppData },
  stdio: 'ignore',
});
console.log(`TEST_APP_PID=${appProcess.pid}`);

let enginePid = null;
let socket = null;
let commandId = 0;
const pending = new Map();

function command(method, params = {}) {
  const id = ++commandId;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`CDP command timed out: ${method}`));
    }, 45000);
    pending.set(id, { resolve, reject, timer });
    socket.send(JSON.stringify({ id, method, params }));
  });
}

async function evaluate(expression) {
  const response = await command('Runtime.evaluate', {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (response.exceptionDetails) {
    throw new Error(response.exceptionDetails.text || 'Renderer evaluation failed');
  }
  return response.result?.value;
}

async function waitForDebugTarget() {
  // The portable target extracts ~164 MB before the app starts, which can take
  // well over a minute on a cold cache. The unpacked and installed targets are
  // ready in seconds, so this only slows down a genuine failure.
  const until = Date.now() + 180000;
  let lastError;
  while (Date.now() < until) {
    let versionInfo = null;
    try {
      versionInfo = await (await fetch(`http://127.0.0.1:${debugPort}/json/version`)).json();
    } catch (error) {
      lastError = error;
    }
    if (versionInfo) {
      // Never test whatever happens to answer on the port: it must be the app
      // this process just spawned, at the version packaged from this source.
      const agent = versionInfo['User-Agent'] || '';
      if (!agent.includes(expectedAgent)) {
        throw new Error(
          `Debug port ${debugPort} is served by a different app (${agent || 'no user agent'}), ` +
            `expected ${expectedAgent}; refusing to test a foreign instance`
        );
      }
      try {
        const response = await fetch(`http://127.0.0.1:${debugPort}/json/list`);
        const targets = await response.json();
        const page = targets.find((target) => target.type === 'page' && target.url.startsWith('file://'));
        if (page) return page;
      } catch (error) {
        lastError = error;
      }
    }
    if (appProcess.exitCode !== null) {
      throw new Error(`SINA exited before renderer startup (exit ${appProcess.exitCode})`);
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`Timed out waiting for packaged renderer${lastError ? `: ${lastError}` : ''}`);
}

async function waitForEngine(port) {
  const until = Date.now() + 45000;
  let status;
  while (Date.now() < until) {
    status = await evaluate('window.electronAPI.engine.getStatus()');
    enginePid = status?.pid ?? enginePid;
    if (status?.state === 'healthy') return status;
    if (status?.state === 'crashed') throw new Error(`Engine crashed: ${status.lastError}`);
    await new Promise((resolve) => setTimeout(resolve, 750));
  }
  throw new Error(`Engine did not become healthy on ${port}: ${JSON.stringify(status)}`);
}

async function verifyTelemetry(status) {
  const response = await fetch(`http://127.0.0.1:${status.port}/telemetry`, {
    headers: { Authorization: `Bearer ${status.token}` },
    signal: AbortSignal.timeout(15000),
  });
  assert.equal(response.status, 200, 'Authenticated telemetry endpoint should respond');
  const reader = response.body.getReader();
  let buffered = '';
  try {
    const until = Date.now() + 12000;
    while (Date.now() < until) {
      const { value, done } = await reader.read();
      if (done) break;
      buffered += new TextDecoder().decode(value);
      for (const line of buffered.split(/\r?\n/)) {
        if (!line.startsWith('data:')) continue;
        const frame = JSON.parse(line.slice(5).trim());
        assert.ok(frame && typeof frame === 'object', 'Telemetry data must be a JSON frame');
        return frame;
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
  throw new Error('Telemetry stream returned no data frame');
}

try {
  const target = await waitForDebugTarget();
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener('open', resolve, { once: true });
    socket.addEventListener('error', reject, { once: true });
  });
  socket.addEventListener('message', (event) => {
    const message = JSON.parse(String(event.data));
    if (message.id !== undefined) {
      const request = pending.get(message.id);
      if (!request) return;
      clearTimeout(request.timer);
      pending.delete(message.id);
      if (message.error) request.reject(new Error(message.error.message));
      else request.resolve(message.result);
    }
  });

  await command('Runtime.enable');
  const renderer = await evaluate(`({
    title: document.title,
    api: typeof window.electronAPI,
    nodeIntegration: typeof window.require,
    processExposure: typeof window.process,
    userAgent: navigator.userAgent
  })`);
  assert.equal(renderer.title, 'SINA Notch');
  assert.equal(renderer.api, 'object', 'Sandboxed preload bridge should be available');
  assert.equal(renderer.nodeIntegration, 'undefined', 'Renderer must not receive Node require');
  assert.equal(renderer.processExposure, 'undefined', 'Renderer must not receive Node process');
  const chromeVersion = renderer.userAgent.match(/Chrome\/([^ ]+)/)?.[1];
  assert.ok(chromeVersion, 'Packaged Chromium user agent should be available');
  console.log(`RENDERER=${JSON.stringify(renderer)}`);

  // The window is created before React paints; wait for the HUD to mount so
  // the appearance checks below describe the real overlay, not a blank root.
  await evaluate(`new Promise((resolve, reject) => {
    const until = Date.now() + 20000;
    const check = () => {
      const shell = document.querySelector('.notch-island-shell, .notch-capsule');
      if (document.body.classList.contains('is-electron') && shell) return resolve(true);
      if (Date.now() > until) return reject(new Error('HUD never mounted in the packaged renderer'));
      setTimeout(check, 100);
    };
    check();
  })`);

  const appearance = await evaluate(`(() => {
    const shell = document.querySelector('.notch-island-shell, .notch-capsule');
    const shellStyle = shell ? getComputedStyle(shell) : null;
    return {
      htmlBackground: getComputedStyle(document.documentElement).backgroundColor,
      bodyBackground: getComputedStyle(document.body).backgroundColor,
      shellBackground: shellStyle ? shellStyle.backgroundColor : null,
      shellBackdrop: shellStyle ? (shellStyle.backdropFilter || shellStyle.webkitBackdropFilter) : null,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      hasHud: !!shell,
    };
  })()`);
  console.log(`APPEARANCE=${JSON.stringify(appearance)}`);
  assert.equal(appearance.hasHud, true, 'The HUD must render in the packaged window');
  assert.match(
    appearance.htmlBackground,
    /rgba\(0, 0, 0, 0\)|transparent/,
    'The root background must be transparent, never an opaque white page'
  );
  assert.ok(
    appearance.scrollWidth <= appearance.innerWidth + 1,
    `HUD must not overflow horizontally (${appearance.scrollWidth} > ${appearance.innerWidth})`
  );

  const config = await evaluate('window.electronAPI.config.get()');
  assert.equal(config.inputSource, 'synthetic');
  assert.equal(config.scenario, 'approaching_person');
  assert.equal(config.depthProvider, 'mock');

  const deniedLink = await evaluate(`window.electronAPI.openUrl('javascript:alert(1)')`);
  assert.equal(deniedLink.success, false, 'Unsafe external protocols must be rejected');

  // --- packaged security negatives -------------------------------------
  const csp = await evaluate(
    `document.querySelector('meta[http-equiv="Content-Security-Policy"]')?.content || ''`
  );
  assert.ok(csp.includes("script-src 'self'"), 'Packaged renderer must ship its CSP meta tag');
  assert.ok(csp.includes("object-src 'none'"), 'Packaged CSP must disable plugins/objects');
  assert.ok(!csp.includes("'unsafe-eval'"), 'Packaged CSP must not allow eval');

  // NOTE: eval() cannot be used to prove CSP here, because DevTools/CDP
  // evaluation is exempt from the page's CSP. An injected inline <script> is
  // not exempt: script-src 'self' must prevent it from running.
  const inlineBlocked = await evaluate(`new Promise((resolve) => {
    window.__cspInlineRan = false;
    const el = document.createElement('script');
    el.textContent = 'window.__cspInlineRan = true';
    document.head.appendChild(el);
    setTimeout(() => { el.remove(); resolve(window.__cspInlineRan === false); }, 250);
  })`);
  assert.equal(inlineBlocked, true, 'CSP must block injected inline scripts in the packaged renderer');

  const remoteScriptBlocked = await evaluate(`new Promise((resolve) => {
    const el = document.createElement('script');
    el.src = 'https://example.invalid/csp-probe.js';
    el.onload = () => { el.remove(); resolve(false); };
    el.onerror = () => { el.remove(); resolve(true); };
    document.head.appendChild(el);
    setTimeout(() => resolve(true), 2500);
  })`);
  assert.equal(remoteScriptBlocked, true, 'CSP must block scripts from untrusted origins');
  console.log('CSP=ENFORCED');

  const entryUrl = await evaluate('location.href');
  await evaluate(
    `(() => { try { location.href = 'https://example.invalid/pwn'; } catch (error) {} return true; })()`
  );
  await new Promise((resolve) => setTimeout(resolve, 2000));
  const urlAfterNavigationAttempt = await evaluate('location.href');
  assert.equal(
    urlAfterNavigationAttempt,
    entryUrl,
    'Renderer-initiated navigation to an untrusted origin must be blocked'
  );
  console.log('NAVIGATION=BLOCKED');

  const popupDenied = await evaluate(
    `(() => { const opened = window.open('https://example.invalid/pwn'); return opened === null || opened === undefined; })()`
  );
  assert.equal(popupDenied, true, 'Untrusted window.open must be denied');

  const bridgeKeys = await evaluate('Object.keys(window.electronAPI).sort()');
  assert.ok(
    !bridgeKeys.some((key) => /^(ipc|send|invoke|require|process)$/i.test(key)),
    `Preload must not expose a generic IPC bridge (got ${bridgeKeys.join(',')})`
  );
  console.log(`BRIDGE_KEYS=${bridgeKeys.join(',')}`);

  await evaluate('window.electronAPI.setIgnoreMouseEvents(false)');
  await evaluate('window.electronAPI.setIgnoreMouseEvents(true)');
  await evaluate('window.electronAPI.resizeWindow(360, 72, false)');
  await evaluate('window.electronAPI.resizeWindow(240, 52, false)');

  const initialStatus = await waitForEngine(config.telemetryPort);
  enginePid = initialStatus.pid;
  assert.equal(initialStatus.isExternal, false, 'Engine should use the bundled local process');
  const healthResponse = await fetch(`http://127.0.0.1:${initialStatus.port}/health`);
  assert.equal(healthResponse.status, 200);
  const health = await healthResponse.json();
  assert.equal(health.ok, true);
  const frame = await verifyTelemetry(initialStatus);

  // Regression guard: the renderer CSP must allow the *configured* telemetry
  // port, not a hardcoded 8765. When it did not, the HUD silently fell back to
  // its simulator and labelled live camera frames as SIMULATED.
  const bridgeAllowed = await evaluate(
    "fetch('http://127.0.0.1:' + " + String(config.telemetryPort) + " + '/health').then((r) => r.ok).catch(() => false)"
  );
  assert.equal(bridgeAllowed, true, 'Renderer CSP must allow the configured telemetry port');
  console.log('CSP_PORT_ALLOWED=' + config.telemetryPort);

  console.log(`ENGINE=${JSON.stringify(initialStatus)}`);
  console.log(`TELEMETRY=${JSON.stringify(frame)}`);

  await evaluate('window.__engineEvents = []; window.electronAPI.engine.onStatusChange((status) => window.__engineEvents.push(status.state))');
  // Capture the result instead of awaiting the invoke inside the page: CDP's
  // awaitPromise on an Electron IPC promise is unreliable here, while the
  // renderer's own promise resolves normally. Polling the captured value
  // proves the same thing without depending on CDP plumbing.
  await evaluate('window.__restartResult = null; window.__restartError = null; window.electronAPI.engine.restart().then((s) => { window.__restartResult = s; }).catch((e) => { window.__restartError = String(e); })');
  const restartDeadline = Date.now() + 40000;
  let restarted = null;
  while (Date.now() < restartDeadline) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    const state = await evaluate('({ result: window.__restartResult, error: window.__restartError })');
    if (state.error) throw new Error(`Engine restart rejected: ${state.error}`);
    if (state.result) { restarted = state.result; break; }
  }
  assert.ok(restarted, 'Engine restart should resolve within 40s');
  enginePid = restarted?.pid ?? enginePid;
  const healthyAfterRestart = await waitForEngine(config.telemetryPort);
  assert.equal(healthyAfterRestart.state, 'healthy');
  const eventCount = await evaluate('window.__engineEvents.length');
  assert.ok(eventCount > 0, 'Engine status-change IPC should reach the renderer');
  await evaluate('window.electronAPI.engine.stop()');
  await new Promise((resolve) => setTimeout(resolve, 1000));
  const stopped = await evaluate('window.electronAPI.engine.getStatus()');
  assert.equal(stopped.state, 'stopped');

  const appExit = new Promise((resolve, reject) => {
    if (appProcess.exitCode !== null) {
      resolve(appProcess.exitCode);
      return;
    }
    const timer = setTimeout(() => reject(new Error('SINA did not exit after closeApp IPC')), 30000);
    appProcess.once('exit', (code) => {
      clearTimeout(timer);
      resolve(code);
    });
  });
  const closeAck = await evaluate('window.electronAPI.closeApp()');
  assert.equal(closeAck?.success, true, 'closeApp should acknowledge before the app exits');
  await appExit;
  socket.close();
  socket = null;

  assert.ok(fs.existsSync(configPath), 'User configuration should persist after shutdown');
  assert.ok(fs.existsSync(path.join(appDataDir, 'logs', 'engine.log')), 'Engine logs should persist after shutdown');
  console.log('RESULT=PASS renderer/preload/IPC, secure defaults, engine, telemetry, restart, shutdown, user data');
} catch (error) {
  console.error(error);
  if (enginePid) console.error(`TEST_ENGINE_PID=${enginePid}`);
  if (socket?.readyState === WebSocket.OPEN) {
    try {
      await evaluate('window.electronAPI.closeApp()');
    } catch {}
  }
  if (appProcess.exitCode === null) appProcess.unref();
  process.exitCode = 1;
} finally {
  for (const request of pending.values()) {
    clearTimeout(request.timer);
    request.reject(new Error('Smoke test finished'));
  }
  pending.clear();
  if (socket?.readyState === WebSocket.OPEN) socket.close();
}
