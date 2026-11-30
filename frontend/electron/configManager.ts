import { app } from 'electron';
import fs from 'fs';
import path from 'path';

export interface SinaDesktopConfig {
  configVersion?: number;
  telemetryPort: number;
  autoStartEngine: boolean;
  inputSource: 'synthetic' | 'webcam' | 'camera';
  webcamIndex: string;
  scenario: string;
  depthProvider: 'mock' | 'oak' | 'monocular';
  detector?: 'auto' | 'onnx' | 'yolo' | 'motion' | 'none';
  audioMuted: boolean;
  clickThroughOnIdle: boolean;
  alwaysOnTop: boolean;
  savedWindowPos: { x: number; y: number } | null;
}

const DEFAULT_CONFIG: SinaDesktopConfig = {
  configVersion: 1,
  telemetryPort: 8765,
  autoStartEngine: true,
  inputSource: 'synthetic',
  webcamIndex: '0',
  scenario: 'approaching_person',
  depthProvider: 'mock',
  detector: 'auto',
  audioMuted: false,
  clickThroughOnIdle: true,
  alwaysOnTop: true,
  savedWindowPos: null,
};

const INPUT_SOURCES = new Set(['synthetic', 'webcam', 'camera']);
const DEPTH_PROVIDERS = new Set(['mock', 'oak', 'monocular']);
const DETECTORS = new Set(['auto', 'onnx', 'yolo', 'motion', 'none']);

/**
 * The renderer may send arbitrary objects over IPC. Only known keys with the
 * expected primitive types are accepted, so a compromised renderer cannot
 * persist nonsense (or unexpected extra keys) into the user's config file.
 */
export function sanitizeConfigPatch(patch: unknown): Partial<SinaDesktopConfig> {
  if (!patch || typeof patch !== 'object' || Array.isArray(patch)) return {};
  const p = patch as Record<string, unknown>;
  const out: Partial<SinaDesktopConfig> = {};

  for (const key of ['autoStartEngine', 'audioMuted', 'clickThroughOnIdle', 'alwaysOnTop'] as const) {
    if (typeof p[key] === 'boolean') out[key] = p[key] as boolean;
  }
  if (typeof p.telemetryPort === 'number' && Number.isInteger(p.telemetryPort) && p.telemetryPort >= 1024 && p.telemetryPort <= 65535) {
    out.telemetryPort = p.telemetryPort;
  }
  if (typeof p.inputSource === 'string' && INPUT_SOURCES.has(p.inputSource)) {
    out.inputSource = p.inputSource as SinaDesktopConfig['inputSource'];
  }
  if (typeof p.webcamIndex === 'string' && /^\d{1,2}$/.test(p.webcamIndex)) {
    out.webcamIndex = p.webcamIndex;
  }
  if (typeof p.scenario === 'string' && /^[a-z][a-z0-9_]{0,39}$/.test(p.scenario)) {
    out.scenario = p.scenario;
  }
  if (typeof p.depthProvider === 'string' && DEPTH_PROVIDERS.has(p.depthProvider)) {
    out.depthProvider = p.depthProvider as SinaDesktopConfig['depthProvider'];
  }
  if (typeof p.detector === 'string' && DETECTORS.has(p.detector)) {
    out.detector = p.detector as SinaDesktopConfig['detector'];
  }
  const pos = p.savedWindowPos;
  if (pos === null) {
    out.savedWindowPos = null;
  } else if (pos && typeof pos === 'object') {
    const { x, y } = pos as Record<string, unknown>;
    if (typeof x === 'number' && typeof y === 'number' && Number.isFinite(x) && Number.isFinite(y) && Math.abs(x) < 32000 && Math.abs(y) < 32000) {
      out.savedWindowPos = { x: Math.round(x), y: Math.round(y) };
    }
  }
  return out;
}

export class ConfigManager {
  private configPath: string;
  private currentConfig: SinaDesktopConfig;

  constructor() {
    const userData = app.getPath('userData');
    this.configPath = path.join(userData, 'sina-config.json');
    this.currentConfig = this.loadConfig();
  }

  private loadConfig(): SinaDesktopConfig {
    try {
      if (fs.existsSync(this.configPath)) {
        const raw = fs.readFileSync(this.configPath, 'utf8');
        const parsed = JSON.parse(raw);
        const merged = { ...DEFAULT_CONFIG, ...sanitizeConfigPatch(parsed) as SinaDesktopConfig };

        // 0.2.0 wrote detector:'none' for webcam sources before the ONNX
        // detector existed. That combination silently disables perception,
        // so migrate it once instead of shipping a HUD that never detects.
        if (parsed.configVersion === undefined) {
          if (merged.detector === 'none' && merged.inputSource !== 'synthetic') {
            console.log('[ConfigManager] migrating detector "none" -> "auto"');
            merged.detector = 'auto';
          }
          merged.configVersion = 1;
          try {
            fs.writeFileSync(this.configPath, JSON.stringify(merged, null, 2), 'utf8');
          } catch (err) {
            console.warn('[ConfigManager] could not persist migrated config:', err);
          }
        }
        return merged;
      }
    } catch (err) {
      console.warn('[ConfigManager] Failed to read config file, using defaults:', err);
    }
    return { ...DEFAULT_CONFIG };
  }

  public getConfig(): SinaDesktopConfig {
    return { ...this.currentConfig };
  }

  public setConfig(patch: Partial<SinaDesktopConfig>): SinaDesktopConfig {
    this.currentConfig = { ...this.currentConfig, ...patch };
    try {
      const dir = path.dirname(this.configPath);
      if (!fs.existsSync(dir)) {
        fs.mkdirSync(dir, { recursive: true });
      }
      fs.writeFileSync(this.configPath, JSON.stringify(this.currentConfig, null, 2), 'utf8');
    } catch (err) {
      console.error('[ConfigManager] Failed to persist config:', err);
    }
    return { ...this.currentConfig };
  }

  public resetConfig(): SinaDesktopConfig {
    this.currentConfig = { ...DEFAULT_CONFIG };
    try {
      if (fs.existsSync(this.configPath)) {
        fs.unlinkSync(this.configPath);
      }
    } catch (err) {
      console.warn('[ConfigManager] Failed to delete config file on reset:', err);
    }
    return { ...this.currentConfig };
  }
}
