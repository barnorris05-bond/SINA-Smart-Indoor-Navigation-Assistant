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
        const merged = { ...DEFAULT_CONFIG, ...parsed };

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
