import assert from 'node:assert/strict';
import test from 'node:test';
import { clampToDisplays, unionBounds, centerTopPosition, clampSize } from '../dist-electron/geometry.mjs';

const primary = { x: 0, y: 0, width: 1920, height: 1040 };
const left = { x: -1920, y: 0, width: 1920, height: 1080 };
const tall = { x: 1920, y: -200, width: 1280, height: 1400 };

test('a saved position on a secondary display is preserved exactly', () => {
  const r = clampToDisplays(2500, 300, 240, 52, [primary, tall]);
  assert.deepEqual(r, { x: 2500, y: 300, width: 240, height: 52 });
});

test('negative coordinates (display left of primary) are valid', () => {
  const r = clampToDisplays(-1800, 100, 440, 660, [primary, left]);
  assert.deepEqual(r, { x: -1800, y: 100, width: 440, height: 660 });
});

test('a position from an unplugged display is pulled onto the nearest one', () => {
  const r = clampToDisplays(-5000, 200, 240, 52, [primary]);
  assert.equal(r.x, 0);
  assert.equal(r.y, 200);
});

test('oversized window is aligned to the display origin instead of off-screen', () => {
  const r = clampToDisplays(-50, -50, 240, 52, [primary]);
  assert.deepEqual(r, { x: 0, y: 0, width: 240, height: 52 });
});

test('window is clamped inside the work area when dragged past an edge', () => {
  const r = clampToDisplays(99999, 99999, 240, 52, [primary]);
  assert.equal(r.x, 1920 - 240);
  assert.equal(r.y, 1040 - 52);
});

test('the display with the largest overlap wins', () => {
  // Straddling the seam, mostly on the left display.
  const r = clampToDisplays(-100, 500, 240, 52, [primary, left]);
  assert.ok(r.x <= 0);
  assert.equal(r.y, 500);
});

test('union covers negative and tall monitors', () => {
  assert.deepEqual(unionBounds([primary, left, tall]), {
    x: -1920,
    y: -200,
    width: 5120,
    height: 1400,
  });
});

test('centering follows the work area offset (taskbar on the left)', () => {
  const r = centerTopPosition(240, 52, { x: 80, y: 0, width: 1840, height: 1040 }, 14);
  assert.deepEqual(r, { x: 80 + (1840 - 240) / 2, y: 14, width: 240, height: 52 });
});

test('renderer sizes are clamped and non-finite values ignored', () => {
  assert.deepEqual(clampSize(99999, 1, 120, 40, 1200, 900), { width: 1200, height: 40 });
  assert.deepEqual(clampSize(Number.NaN, Number.POSITIVE_INFINITY, 120, 40, 1200, 900), {
    width: 120,
    height: 40,
  });
});
