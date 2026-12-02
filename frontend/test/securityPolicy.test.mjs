import assert from 'node:assert/strict';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';
import { isAllowedExternalUrl, isTrustedIpcSender, isTrustedRendererUrl } from '../dist-electron/securityPolicy.mjs';

test('packaged renderer navigation is limited to its exact local entry point', () => {
  const trusted = pathToFileURL(path.resolve('release-test', 'app.asar', 'dist', 'index.html')).href;
  const sibling = pathToFileURL(path.resolve('release-test', 'app.asar', 'dist', 'other.html')).href;

  assert.equal(isTrustedRendererUrl(trusted, trusted), true);
  assert.equal(isTrustedRendererUrl(`${trusted}?bridge=http://attacker.invalid`, trusted), false);
  assert.equal(isTrustedRendererUrl(sibling, trusted), false);
  assert.equal(isTrustedRendererUrl('https://github.com/', trusted), false);
});

test('development navigation only trusts the configured loopback page', () => {
  assert.equal(isTrustedRendererUrl('http://localhost:5173/', 'http://localhost:5173/'), true);
  assert.equal(isTrustedRendererUrl('http://127.0.0.1:5173/', 'http://localhost:5173/'), false);
  assert.equal(isTrustedRendererUrl('http://localhost:5174/', 'http://localhost:5173/'), false);
  assert.equal(isTrustedRendererUrl('https://localhost:5173/', 'http://localhost:5173/'), false);
});

const TRUSTED = 'file:///C:/SINA/resources/app.asar/dist/index.html';

function fakeOwnedWindow({ url = TRUSTED, destroyed = false } = {}) {
  const mainFrame = { url };
  const webContents = { id: 1, mainFrame };
  return {
    window: { isDestroyed: () => destroyed, webContents },
    webContents,
    mainFrame,
  };
}

function eventFrom(webContents, senderFrame) {
  return { sender: webContents, senderFrame };
}

test('IPC is accepted only from the owned window main frame at the trusted URL', () => {
  const { window, webContents, mainFrame } = fakeOwnedWindow();
  assert.equal(isTrustedIpcSender(eventFrom(webContents, mainFrame), window, TRUSTED), true);
});

test('IPC from a foreign renderer, subframe, destroyed window or wrong origin is rejected', () => {
  const { window, webContents, mainFrame } = fakeOwnedWindow();

  // A different BrowserWindow/WebContents that forged the same URL.
  const foreign = { id: 99, mainFrame: { url: TRUSTED } };
  assert.equal(isTrustedIpcSender(eventFrom(foreign, foreign.mainFrame), window, TRUSTED), false);

  // The right WebContents but a subframe (iframe) inside it.
  const subframe = { url: TRUSTED };
  assert.equal(isTrustedIpcSender(eventFrom(webContents, subframe), window, TRUSTED), false);

  // Correct sender, but navigation already left the trusted entry point.
  const navigated = fakeOwnedWindow({ url: 'https://attacker.invalid/app' });
  assert.equal(isTrustedIpcSender(eventFrom(navigated.webContents, navigated.mainFrame), navigated.window, TRUSTED), false);

  // Window torn down mid-flight.
  const destroyed = fakeOwnedWindow({ destroyed: true });
  assert.equal(isTrustedIpcSender(eventFrom(destroyed.webContents, destroyed.mainFrame), destroyed.window, TRUSTED), false);

  // No trusted baseline recorded yet (pre-load).
  assert.equal(isTrustedIpcSender(eventFrom(webContents, mainFrame), window, null), false);

  // Malformed sender frame must be rejected, not throw.
  assert.equal(isTrustedIpcSender({ sender: webContents, senderFrame: null }, window, TRUSTED), false);
  assert.equal(isTrustedIpcSender(eventFrom(webContents, mainFrame), null, TRUSTED), false);
});

test('external links are restricted to official HTTPS SINA release pages', () => {
  assert.equal(isAllowedExternalUrl('https://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant/releases/tag/v0.4.0'), true);
  assert.equal(isAllowedExternalUrl('http://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant/releases'), false);
  assert.equal(isAllowedExternalUrl('https://github.com.attacker.invalid/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant/releases'), false);
  assert.equal(isAllowedExternalUrl('https://github.com/attacker/SINA-Smart-Indoor-Navigation-Assistant/releases'), false);
  assert.equal(isAllowedExternalUrl('javascript:alert(1)'), false);
});
