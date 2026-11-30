/**
 * Pure window-placement geometry, kept free of Electron imports so it can be
 * unit tested without a running desktop session.
 *
 * All values are DIP (device independent pixels) — the same coordinate space
 * Electron's `screen` module and `BrowserWindow.setBounds` use, so negative
 * coordinates for displays left of / above the primary monitor are valid.
 */

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

function intersectionArea(a: Rect, b: Rect): number {
  const left = Math.max(a.x, b.x);
  const right = Math.min(a.x + a.width, b.x + b.width);
  const top = Math.max(a.y, b.y);
  const bottom = Math.min(a.y + a.height, b.y + b.height);
  if (right <= left || bottom <= top) return 0;
  return (right - left) * (bottom - top);
}

function centerDistanceSq(a: Rect, b: Rect): number {
  const ax = a.x + a.width / 2;
  const ay = a.y + a.height / 2;
  const bx = b.x + b.width / 2;
  const by = b.y + b.height / 2;
  return (ax - bx) ** 2 + (ay - by) ** 2;
}

/** Bounding box of every display, used for full-desktop overlays. */
export function unionBounds(rects: Rect[]): Rect {
  if (rects.length === 0) return { x: 0, y: 0, width: 0, height: 0 };
  let left = Infinity;
  let top = Infinity;
  let right = -Infinity;
  let bottom = -Infinity;
  for (const r of rects) {
    left = Math.min(left, r.x);
    top = Math.min(top, r.y);
    right = Math.max(right, r.x + r.width);
    bottom = Math.max(bottom, r.y + r.height);
  }
  return { x: left, y: top, width: right - left, height: bottom - top };
}

/**
 * Constrain a requested window rect to the display it overlaps most, so a HUD
 * restored after a monitor was unplugged cannot land off-screen. With no
 * overlap at all the nearest display by centre distance is used.
 */
export function clampToDisplays(x: number, y: number, width: number, height: number, areas: Rect[]): Rect {
  if (areas.length === 0) return { x, y, width, height };

  const candidate: Rect = { x, y, width, height };
  let best = areas[0];
  let bestScore = intersectionArea(candidate, areas[0]);
  for (const area of areas.slice(1)) {
    const score = intersectionArea(candidate, area);
    if (score > bestScore) {
      best = area;
      bestScore = score;
    }
  }
  if (bestScore === 0) {
    let bestDist = centerDistanceSq(candidate, areas[0]);
    best = areas[0];
    for (const area of areas.slice(1)) {
      const dist = centerDistanceSq(candidate, area);
      if (dist < bestDist) {
        best = area;
        bestDist = dist;
      }
    }
  }

  const maxX = best.x + Math.max(0, best.width - width);
  const maxY = best.y + Math.max(0, best.height - height);
  return {
    x: Math.round(Math.min(Math.max(x, best.x), maxX)),
    y: Math.round(Math.min(Math.max(y, best.y), maxY)),
    width,
    height,
  };
}

/** Default notch placement: horizontally centred at the top of a display. */
export function centerTopPosition(width: number, height: number, area: Rect, topMargin: number): Rect {
  return {
    x: Math.round(area.x + (area.width - width) / 2),
    y: Math.round(area.y + topMargin),
    width,
    height,
  };
}

/** Clamp renderer-requested window sizes before they reach setBounds. */
export function clampSize(
  width: number,
  height: number,
  minWidth: number,
  minHeight: number,
  maxWidth: number,
  maxHeight: number
): { width: number; height: number } {
  const w = Number.isFinite(width) ? Math.round(width) : minWidth;
  const h = Number.isFinite(height) ? Math.round(height) : minHeight;
  return {
    width: Math.min(Math.max(w, minWidth), maxWidth),
    height: Math.min(Math.max(h, minHeight), maxHeight),
  };
}
