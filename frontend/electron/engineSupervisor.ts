import { app } from 'electron';
import { spawn, execFile, ChildProcess } from 'child_process';
import fs from 'fs';
import path from 'path';
import crypto from 'crypto';
import http from 'http';
import type { SinaDesktopConfig } from './configManager';

export type EngineState = 'stopped' | 'starting' | 'healthy' | 'degraded' | 'crashed' | 'stopping';

export interface EngineStatus {
  state: EngineState;
  pid: number | null;
  port: number;
  token: string | null;
  uptimeSeconds: number;
  lastError: string | null;
  isExternal: boolean;
}

export class EngineSupervisor {
  private state: EngineState = 'stopped';
  private process: ChildProcess | null = null;
  private pid: number | null = null;
  private port = 8765;
  private token: string | null = null;
  private startTime = 0;
  private lastError: string | null = null;
  private isExternal = false;
  private healthTimer: NodeJS.Timeout | null = null;
  private statusListeners: Array<(status: EngineStatus) => void> = [];
  private logStream: fs.WriteStream | null = null;
  private restartCount = 0;
  private lastRestartTime = 0;

  constructor() {
    this.token = (!app.isPackaged && process.env.SINA_BRIDGE_TOKEN) || crypto.randomBytes(24).toString('hex');
    this.setupProcessCleanup();
  }

  public getStatus(): EngineStatus {
    const uptimeSeconds = this.startTime > 0 && (this.state === 'healthy' || this.state === 'starting')
      ? Math.floor((Date.now() - this.startTime) / 1000)
      : 0;

    return {
      state: this.state,
      pid: this.pid,
      port: this.port,
      token: this.token,
      uptimeSeconds,
      lastError: this.lastError,
      isExternal: this.isExternal,
    };
  }

  public onStatusChange(cb: (status: EngineStatus) => void): () => void {
    this.statusListeners.push(cb);
    return () => {
      this.statusListeners = this.statusListeners.filter((l) => l !== cb);
    };
  }

  private notifyStatus(): void {
    const s = this.getStatus();
    for (const cb of this.statusListeners) {
      try {
        cb(s);
      } catch (err) {
        console.warn('[EngineSupervisor] Listener error:', err);
      }
    }
  }

  private setState(newState: EngineState, error: string | null = null): void {
    this.state = newState;
    if (error !== null) this.lastError = error;
    // A recovered engine must not keep advertising the crash that preceded it.
    else if (newState === 'healthy') this.lastError = null;
    this.notifyStatus();
  }

  public async checkHealth(port: number): Promise<boolean> {
    return new Promise((resolve) => {
      let settled = false;
      const finish = (ok: boolean) => {
        if (settled) return;
        settled = true;
        clearTimeout(guard);
        resolve(ok);
      };
      // Hard deadline: the socket `timeout` option only fires on inactivity,
      // and a reused keep-alive socket can stay open but dead. Without this
      // guard a restart could await a health check that never settles, so the
      // HUD would sit on "restarting" indefinitely.
      const guard = setTimeout(() => {
        req.destroy();
        finish(false);
      }, 2500);
      const req = http.request(
        {
          hostname: '127.0.0.1',
          port,
          path: '/health',
          method: 'GET',
          timeout: 1500,
          // Never reuse a pooled socket: after an engine restart the previous
          // keep-alive connection points at a process that no longer exists.
          agent: false,
          headers: { Connection: 'close' },
        },
        (res) => {
          let data = '';
          res.on('data', (chunk) => { data += chunk; });
          res.on('end', () => {
            try {
              const parsed = JSON.parse(data);
              finish(Boolean(parsed && parsed.ok === true));
            } catch {
              finish(false);
            }
          });
          res.on('error', () => finish(false));
        }
      );
      req.on('error', () => finish(false));
      req.on('timeout', () => {
        req.destroy();
        finish(false);
      });
      req.end();
    });
  }

  private findPythonAndEntry(): { pythonPath: string; entryPath: string; isBundledExe: boolean } {
    if (app.isPackaged) {
      const engineDir = path.join(process.resourcesPath, 'engine');
      const bundledExe = path.join(engineDir, 'sina-engine.exe');
      if (fs.existsSync(bundledExe)) {
        return { pythonPath: bundledExe, entryPath: '', isBundledExe: true };
      }

      return {
        pythonPath: path.join(process.resourcesPath, 'python', 'python.exe'),
        entryPath: path.join(engineDir, 'main.py'),
        isBundledExe: false,
      };
    }

    // 1. Check for bundled engine executable (e.g. from PyInstaller in resources)
    const bundledExePaths = [
      path.join(process.resourcesPath || '', 'engine', 'sina-engine.exe'),
      path.join(app.getAppPath(), 'engine', 'sina-engine.exe'),
    ];
    for (const p of bundledExePaths) {
      if (fs.existsSync(p)) {
        return { pythonPath: p, entryPath: '', isBundledExe: true };
      }
    }

    // 2. Locate main.py entry point and pair with dedicated .venv if present
    const candidateEntries = [
      process.env.SINA_ROOT ? path.join(process.env.SINA_ROOT, 'main.py') : '',
      path.join(process.resourcesPath || '', 'engine', 'main.py'),
      path.resolve(app.getAppPath(), '../main.py'),
      path.resolve(app.getAppPath(), 'main.py'),
      path.resolve(app.getAppPath(), '../../main.py'),
      path.resolve(process.cwd(), 'main.py'),
      path.resolve(process.cwd(), '../main.py'),
    ].filter(Boolean);

    let foundEntry: string | null = null;
    let foundPython = 'python';

    // Prioritize an entry that has an active virtualenv next to it
    for (const p of candidateEntries) {
      if (fs.existsSync(p)) {
        const dir = path.dirname(p);
        const venvPy = path.join(dir, '.venv', 'Scripts', 'python.exe');
        const altVenvPy = path.join(dir, 'venv', 'Scripts', 'python.exe');
        if (fs.existsSync(venvPy)) {
          foundEntry = path.resolve(p);
          foundPython = path.resolve(venvPy);
          break;
        } else if (fs.existsSync(altVenvPy)) {
          foundEntry = path.resolve(p);
          foundPython = path.resolve(altVenvPy);
          break;
        }
        if (!foundEntry) {
          foundEntry = path.resolve(p);
        }
      }
    }

    // 2a. A packaged Python runtime is the preferred interpreter: it needs
    //     no PATH install and no user setup, so a clean machine just works.
    if (foundEntry) {
      const bundledPy = path.join(process.resourcesPath || '', 'python', 'python.exe');
      if (fs.existsSync(bundledPy)) {
        return {
          pythonPath: bundledPy,
          entryPath: path.resolve(foundEntry),
          isBundledExe: false,
        };
      }
    }

    // 2b. Walk up from the resolved entry point. A repo checkout (or the
    //     unpacked build inside it) keeps its virtualenv at the project root,
    //     which is the intended interpreter for that tree. No path is
    //     hardcoded here: the entry's own ancestors are searched.
    if (foundEntry) {
      let dir = path.dirname(foundEntry);
      for (let depth = 0; depth < 6; depth++) {
        for (const venvName of ['.venv', 'venv']) {
          const candidate = path.join(dir, venvName, 'Scripts', 'python.exe');
          if (fs.existsSync(candidate)) {
            return {
              pythonPath: path.resolve(candidate),
              entryPath: path.resolve(foundEntry),
              isBundledExe: false,
            };
          }
        }
        const parent = path.dirname(dir);
        if (parent === dir) break;
        dir = parent;
      }
    }

    // 3. Fallback Python executable search if companion virtualenv was not found
    if (foundPython === 'python') {
      const candidatePythons: string[] = [];
      if (process.env.SINA_PYTHON) {
        candidatePythons.push(process.env.SINA_PYTHON);
      }
      candidatePythons.push(
        path.resolve(app.getAppPath(), '../.venv/Scripts/python.exe'),
        path.resolve(process.cwd(), '.venv/Scripts/python.exe'),
        'python',
        'py'
      );

      for (const p of candidatePythons) {
        if (p.includes(path.sep) && fs.existsSync(p)) {
          foundPython = path.resolve(p);
          break;
        }
      }
    }

    return {
      pythonPath: foundPython,
      entryPath: foundEntry || '',
      isBundledExe: false,
    };
  }

  public async start(config: SinaDesktopConfig): Promise<EngineStatus> {
    if (this.state === 'healthy' || this.state === 'starting') {
      return this.getStatus();
    }

    this.port = config.telemetryPort || 8765;

    // Check if an existing backend is already running
    const alreadyRunning = await this.checkHealth(this.port);
    if (alreadyRunning) {
      console.log(`[EngineSupervisor] Found active SINA bridge on 127.0.0.1:${this.port}`);
      this.isExternal = true;
      this.pid = null;
      this.startTime = Date.now();
      this.setState('healthy');
      this.startHealthPolling();
      return this.getStatus();
    }

    this.isExternal = false;
    this.setState('starting');

    const { pythonPath, entryPath, isBundledExe } = this.findPythonAndEntry();
    console.log(`[EngineSupervisor] Launching engine: ${pythonPath} ${entryPath}`);

    if (!isBundledExe && (!entryPath || !fs.existsSync(entryPath))) {
      const missingErr = `Cannot launch SINA Python engine: main.py not found in any expected location.`;
      console.error(`[EngineSupervisor] ${missingErr}`);
      this.setState('crashed', missingErr);
      return this.getStatus();
    }

    // Build arguments
    const args: string[] = [];
    if (!isBundledExe) {
      args.push(entryPath);
    }
    args.push('--telemetry-port', String(this.port));
    if (this.token) {
      args.push('--telemetry-token', this.token);
    }
    // Orphan prevention: if this Electron main process dies without running
    // its cleanup hooks, the engine notices and exits instead of holding the
    // camera forever.
    args.push('--parent-pid', String(process.pid));
    args.push('--headless');
    // The HUD reads camera state from the engine's loopback camera IPC bridge
    // (127.0.0.1:8766, separate from telemetry on 8765). It runs for every
    // source: a synthetic run reports SIMULATED, which is how the HUD knows no
    // camera is expected instead of showing a false "bridge offline" alarm.
    args.push('--ipc-port', '8766');

    if (config.inputSource === 'webcam') {
      args.push('--webcam', config.webcamIndex || '0');
      if (config.detector && config.detector !== 'auto') {
        args.push('--detector', config.detector);
      } else {
        args.push('--detector', 'auto');
      }
    } else if (config.inputSource === 'camera') {
      args.push('--camera');
      if (config.detector && config.detector !== 'auto') {
        args.push('--detector', config.detector);
      }
    } else {
      args.push('--scenario', config.scenario || 'approaching_person');
      args.push('--loop');
      if (config.detector && config.detector !== 'auto') {
        args.push('--detector', config.detector);
      }
    }

    if (config.depthProvider && config.depthProvider !== 'mock') {
      args.push('--provider', config.depthProvider);
    }
    if (config.audioMuted) {
      args.push('--no-audio');
    }

    // Setup logging
    try {
      const logsDir = path.join(app.getPath('userData'), 'logs');
      if (!fs.existsSync(logsDir)) fs.mkdirSync(logsDir, { recursive: true });
      this.logStream = fs.createWriteStream(path.join(logsDir, 'engine.log'), { flags: 'a' });
      this.logStream.write(`\n--- SINA Engine Launch: ${new Date().toISOString()} ---\n`);
    } catch (e) {
      console.warn('[EngineSupervisor] Unable to open engine.log stream:', e);
    }

    const env: NodeJS.ProcessEnv = {};
    for (const name of [
      'PATH', 'SystemRoot', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE',
      'LOCALAPPDATA', 'APPDATA', 'PROGRAMDATA', 'HOMEDRIVE', 'HOMEPATH',
      'CUDA_PATH', 'HOME', 'TMPDIR', 'LANG', 'LC_ALL',
    ]) {
      const value = process.env[name];
      if (value) env[name] = value;
    }
    Object.assign(env, {
      PYTHONUNBUFFERED: '1',
      SINA_BRIDGE_TOKEN: this.token || '',
    });

    try {
      const child = spawn(pythonPath, args, {
        cwd: entryPath ? path.dirname(entryPath) : process.cwd(),
        env,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      });

      this.process = child;
      this.pid = child.pid || null;
      this.startTime = Date.now();

      child.stdout?.on('data', (data) => {
        const msg = data.toString();
        this.logStream?.write(msg);
      });

      child.stderr?.on('data', (data) => {
        const msg = data.toString();
        this.logStream?.write(`[ERR] ${msg}`);
      });

      child.on('error', (err) => {
        console.error('[EngineSupervisor] Engine spawn error:', err);
        this.setState('crashed', err.message);
      });

      child.on('exit', (code, signal) => {
        console.log(`[EngineSupervisor] Engine exited with code ${code}, signal ${signal}`);
        this.process = null;
        this.pid = null;
        this.stopHealthPolling();

        if (this.state === 'stopping') {
          this.setState('stopped');
        } else {
          this.handleUnexpectedExit(config, code);
        }
      });

      // Poll until healthy or timeout (15s)
      const healthy = await this.waitForHealth(15000);
      if (healthy) {
        this.setState('healthy');
        this.startHealthPolling();
      } else {
        if ((this.state as EngineState) === 'starting') {
          this.setState('degraded', 'Bridge failed to respond within 15s');
        }
      }
    } catch (err: any) {
      console.error('[EngineSupervisor] Failed to start engine process:', err);
      this.setState('crashed', err.message);
    }

    return this.getStatus();
  }

  private async waitForHealth(timeoutMs: number): Promise<boolean> {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      if (this.process === null) return false;
      const ok = await this.checkHealth(this.port);
      if (ok) return true;
      await new Promise((r) => setTimeout(r, 600));
    }
    return false;
  }

  private startHealthPolling(): void {
    this.stopHealthPolling();
    this.healthTimer = setInterval(async () => {
      const ok = await this.checkHealth(this.port);
      if (!ok) {
        if (this.state === 'healthy') {
          this.setState('degraded', 'Telemetry bridge unresponsive');
        }
      } else {
        if (this.state === 'degraded' || this.state === 'starting') {
          this.setState('healthy');
        }
      }
    }, 4000);
  }

  private stopHealthPolling(): void {
    if (this.healthTimer) {
      clearInterval(this.healthTimer);
      this.healthTimer = null;
    }
  }

  private handleUnexpectedExit(config: SinaDesktopConfig, exitCode: number | null): void {
    const now = Date.now();
    if (now - this.lastRestartTime > 60000) {
      this.restartCount = 0;
    }
    this.lastRestartTime = now;
    this.restartCount++;

    if (this.restartCount <= 3) {
      console.log(`[EngineSupervisor] Auto-restarting engine (attempt ${this.restartCount}/3) in 2s...`);
      // start() treats 'starting' as "a launch is already in flight" and
      // returns early, so leaving the state there would wedge the supervisor
      // and the engine would never actually come back.
      this.setState('stopped', `Process exited with code ${exitCode}; restarting...`);
      setTimeout(() => {
        this.start(config).catch(() => {});
      }, 2000);
    } else {
      console.error('[EngineSupervisor] Engine crashed too many times in 60s, giving up.');
      this.setState('crashed', `Crashed repeatedly (exit code ${exitCode})`);
    }
  }

  public async stop(): Promise<void> {
    this.stopHealthPolling();
    if (!this.process || this.isExternal) {
      this.setState('stopped');
      return;
    }

    this.setState('stopping');
    const child = this.process;
    const pid = this.pid;

    return new Promise((resolve) => {
      let resolved = false;
      const done = () => {
        if (!resolved) {
          resolved = true;
          this.process = null;
          this.pid = null;
          this.setState('stopped');
          resolve();
        }
      };

      const timer = setTimeout(() => {
        if (pid) {
          if (process.platform === 'win32') {
            this.killWindowsProcessTree(pid, done);
          } else {
            try { child.kill('SIGKILL'); } catch {}
            done();
          }
        } else {
          done();
        }
      }, 3000);

      child.once('exit', () => {
        clearTimeout(timer);
        done();
      });

      try {
        child.kill('SIGINT');
      } catch {
        child.kill();
      }
    });
  }

  public async restart(config: SinaDesktopConfig): Promise<EngineStatus> {
    await this.stop();
    return this.start(config);
  }

  private setupProcessCleanup(): void {
    const clean = () => {
      if (this.process && this.pid && !this.isExternal) {
        console.log('[EngineSupervisor] Cleaning up child process on app termination...');
        if (process.platform === 'win32') this.killWindowsProcessTree(this.pid);
        else this.process.kill('SIGKILL');
      }
    };

    app.on('before-quit', clean);
    app.on('will-quit', clean);
    process.on('exit', clean);
    process.on('SIGINT', () => { clean(); process.exit(0); });
    process.on('SIGTERM', () => { clean(); process.exit(0); });
  }

  private killWindowsProcessTree(pid: number, callback?: () => void): void {
    if (!Number.isSafeInteger(pid) || pid <= 0) {
      callback?.();
      return;
    }
    execFile('taskkill', ['/pid', String(pid), '/T', '/F'], { windowsHide: true }, () => callback?.());
  }
}
