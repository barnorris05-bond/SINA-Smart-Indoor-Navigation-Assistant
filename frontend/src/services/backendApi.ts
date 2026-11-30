import type { Controls } from '../types/notch';

// SINA's Python bridge (app/telemetry_bridge.py) serves:
//   GET  /telemetry  -> text/event-stream, one JSON TelemetryFrame per "data:" line
//   POST /control    -> JSON patch of Controls, replies with current Controls
// Config resolution priority:
// 1. URL search params: ?bridge=http://127.0.0.1:8765&token=xyz
// 2. localStorage: 'SINA_TELEMETRY_BASE', 'SINA_TELEMETRY_TOKEN'
// 3. Environment: import.meta.env.VITE_TELEMETRY_URL, import.meta.env.VITE_TELEMETRY_TOKEN
// 4. Default: http://127.0.0.1:8765 (only if origin is loopback / electron)

const DEFAULT_BASE = 'http://127.0.0.1:8765';

let dynamicBaseUrl: string | null = null;
let dynamicToken: string | null = null;
type BridgeConfigListener = (baseUrl: string | null, token: string | null) => void;
const bridgeConfigListeners: BridgeConfigListener[] = [];

export const onBridgeConfigChange = (cb: BridgeConfigListener): (() => void) => {
  bridgeConfigListeners.push(cb);
  return () => {
    const idx = bridgeConfigListeners.indexOf(cb);
    if (idx !== -1) bridgeConfigListeners.splice(idx, 1);
  };
};

export const setDynamicBridgeConfig = (baseUrl: string | null, token: string | null) => {
  if (baseUrl) dynamicBaseUrl = baseUrl.replace(/\/+$/, '');
  if (token) dynamicToken = token;
  for (const cb of bridgeConfigListeners) {
    try {
      cb(dynamicBaseUrl, dynamicToken);
    } catch {
      /* ignore subscriber error */
    }
  }
};

export const isLoopbackOrigin = (): boolean => {
  if (typeof window === 'undefined') return true;
  const h = window.location.hostname;
  return h === 'localhost' || h === '127.0.0.1' || h === '[::1]' || window.location.protocol === 'file:';
};

export const getBaseUrl = (): string => {
  if (dynamicBaseUrl) return dynamicBaseUrl;
  if (typeof window === 'undefined') return DEFAULT_BASE;
  const searchParams = new URLSearchParams(window.location.search);
  const fromQuery = searchParams.get('bridge');
  if (fromQuery) return fromQuery.replace(/\/+$/, '');
  const fromStorage = window.localStorage?.getItem('SINA_TELEMETRY_BASE');
  if (fromStorage) return fromStorage.replace(/\/+$/, '');
  const fromEnv = (import.meta as any).env?.VITE_TELEMETRY_URL;
  if (fromEnv) return fromEnv.replace(/\/+$/, '');
  return DEFAULT_BASE;
};

export const getAuthToken = (): string | null => {
  if (dynamicToken) return dynamicToken;
  if (typeof window === 'undefined') return null;
  const searchParams = new URLSearchParams(window.location.search);
  return searchParams.get('token') ||
    window.localStorage?.getItem('SINA_TELEMETRY_TOKEN') ||
    (import.meta as any).env?.VITE_TELEMETRY_TOKEN ||
    null;
};

export const shouldAutoConnect = (): boolean => {
  if (typeof window === 'undefined') return false;
  const searchParams = new URLSearchParams(window.location.search);
  if (searchParams.has('bridge')) return true;
  if (window.localStorage?.getItem('SINA_TELEMETRY_BASE')) return true;
  if ((import.meta as any).env?.VITE_TELEMETRY_URL) return true;
  return isLoopbackOrigin();
};

export const getTelemetryUrl = (): string => `${getBaseUrl()}/telemetry`;

export async function postControl(patch: Partial<Controls>): Promise<Controls> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 3000);
  const token = getAuthToken();
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  const isLoopbackTarget = getBaseUrl().includes('127.0.0.1') || getBaseUrl().includes('localhost');
  const fetchOptions: RequestInit & { targetAddressSpace?: string } = {
    method: 'POST',
    headers,
    body: JSON.stringify(patch),
    signal: controller.signal,
  };
  if (isLoopbackTarget) {
    fetchOptions.targetAddressSpace = 'loopback';
  }
  try {
    const res = await fetch(`${getBaseUrl()}/control`, fetchOptions);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return (await res.json()) as Controls;
  } finally {
    clearTimeout(timeout);
  }
}
