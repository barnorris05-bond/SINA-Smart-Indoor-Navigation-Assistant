import type { Controls } from '../types/notch';

// SINA's Python bridge (app/telemetry_bridge.py) serves:
//   GET  /telemetry  -> text/event-stream, one JSON TelemetryFrame per "data:" line
//   POST /control    -> JSON patch of Controls, replies with current Controls
// Override at runtime: localStorage.setItem('SINA_TELEMETRY_BASE', 'http://127.0.0.1:9000')
const DEFAULT_BASE = 'http://127.0.0.1:8765';

export const getBaseUrl = (): string =>
  (typeof window !== 'undefined' && window.localStorage?.getItem('SINA_TELEMETRY_BASE')) ||
  DEFAULT_BASE;

export const getTelemetryUrl = (): string => `${getBaseUrl()}/telemetry`;

export async function postControl(patch: Partial<Controls>): Promise<Controls> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 3000);
  try {
    const res = await fetch(`${getBaseUrl()}/control`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return (await res.json()) as Controls;
  } finally {
    clearTimeout(timeout);
  }
}
