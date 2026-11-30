import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNotchState } from './hooks/useNotchState';
import { useReducedMotion } from './hooks/useReducedMotion';
import { useBackendTelemetry } from './hooks/useBackendTelemetry';
import { useAlertWaveform } from './hooks/useAlertWaveform';
import { useWakeLock } from './hooks/useWakeLock';
import { useSpatialAudio } from './hooks/useSpatialAudio';
import { getTelemetryUrl, setDynamicBridgeConfig } from './services/backendApi';
import { Notch } from './components/Notch';
import { ExpandedPanel } from './components/ExpandedPanel';
import { StateIndicator } from './components/StateIndicator';
import { LiquidWakeOverlay } from './components/LiquidWakeOverlay';
import { AriaAnnouncer } from './components/AriaAnnouncer';
import type { EngineStatus, NotchDiagnostics } from './types/notch';
import { SCENARIOS } from './types/notch';
import {
  Compass,
  Monitor,
  Volume2,
  VolumeX,
  Radio,
  Eye,
  Waves,
  Sparkles,
  AlertOctagon,
  Layers,
  Terminal,
} from 'lucide-react';
import './styles/notch.css';
import './styles/sina.css';

export const App: React.FC = () => {
  const isElectron = typeof window !== 'undefined' && !!window.electronAPI;

  const { mode, frame, provenance, alerts, controls, setControl, frameAgeMs, isExternalSource } = useBackendTelemetry();
  const decision = frame?.decision ?? null;
  const primaryObstacle = frame?.obstacles?.[0];
  const primaryRegion = primaryObstacle?.region ?? 'CENTER';

  // In Electron desktop overlay, start collapsed (idle pill).
  // In Web browser mode (Vercel), start expanded so the entire liquid-glass HUD is immediately visible.
  const { state, diagnosticOpen, setDiagnosticOpen, toggle, collapse, expand } = useNotchState(
    decision,
    isElectron ? 'idle' : 'listening'
  );
  const reducedMotion = useReducedMotion();
  const { speaking, waveform, volume } = useAlertWaveform(alerts[0], controls.audio_muted);

  // Screen Wake Lock & Earcon-first Spatial Audio
  useWakeLock(mode === 'live' || mode === 'stale');
  useSpatialAudio(decision, primaryRegion, controls.audio_muted);

  const [isWakingUp, setIsWakingUp] = useState(isElectron);
  // Mirrors the persisted `clickThroughOnIdle` preference. Main applies it
  // natively at startup; this flag keeps the renderer in sync so hover/expand
  // logic cannot silently re-enable click interception.
  const [clickThroughLocked, setClickThroughLocked] = useState(false);
  const [engineStatus, setEngineStatus] = useState<EngineStatus | null>(null);
  // The native window must track the rendered panel: any transparent
  // remainder of the window still receives clicks while expanded.
  const shellRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isElectron) return;
    window.electronAPI?.config
      .get()
      .then((cfg) => setClickThroughLocked(!!cfg?.clickThroughOnIdle))
      .catch(() => {});
  }, [isElectron]);

  const setClickThroughPersisted = useCallback((locked: boolean) => {
    setClickThroughLocked(locked);
    window.electronAPI?.config?.set({ clickThroughOnIdle: locked }).catch(() => {});
  }, []);

  // Sync with Electron Engine Supervisor when running in desktop mode
  useEffect(() => {
    if (!window.electronAPI?.engine) return;
    window.electronAPI.engine.getStatus().then((status) => {
      setEngineStatus(status);
      if (status.port) {
        setDynamicBridgeConfig(`http://127.0.0.1:${status.port}`, status.token);
      }
    }).catch(() => {});

    const unsubscribe = window.electronAPI.engine.onStatusChange((status) => {
      setEngineStatus(status);
      if (status.port) {
        setDynamicBridgeConfig(`http://127.0.0.1:${status.port}`, status.token);
      }
    });
    return () => unsubscribe();
  }, []);

  const handleRestartEngine = useCallback(() => {
    if (window.electronAPI?.engine) {
      window.electronAPI.engine.restart().catch(console.error);
    }
  }, []);

  // Set platform class on document.body for CSS separation
  useEffect(() => {
    if (typeof document !== 'undefined') {
      if (isElectron) {
        document.body.classList.add('is-electron');
        document.body.classList.remove('is-web');
      } else {
        document.body.classList.add('is-web');
        document.body.classList.remove('is-electron');
      }
    }
  }, [isElectron]);

  useEffect(() => {
    if (isElectron) {
      window.electronAPI?.enterWakeOverlay().catch(() => {});
    }
  }, [isElectron]);

  const handleWakeEnd = useCallback(() => {
    setIsWakingUp(false);
    if (isElectron) {
      window.electronAPI?.exitWakeOverlay().catch(() => {});
    }
  }, [isElectron]);

  const isExpanded = state !== 'idle' && !isWakingUp;

  // Resize native window in Electron to match UI state. The expanded height is
  // measured from the panel instead of hardcoded: a window taller than the
  // panel leaves a transparent strip that silently swallows desktop clicks,
  // and a shorter one clips the HUD.
  useEffect(() => {
    if (!window.electronAPI || isWakingUp) return;
    if (state === 'idle') {
      window.electronAPI.resizeWindow(240, 52, !reducedMotion);
      return;
    }
    const shell = shellRef.current;
    if (!shell) return;

    let pending = 0;
    let lastHeight = 0;
    const applyMeasuredHeight = () => {
      pending = 0;
      const height = Math.ceil(shell.getBoundingClientRect().height);
      if (height < 40 || Math.abs(height - lastHeight) <= 1) return;
      lastHeight = height;
      window.electronAPI?.resizeWindow(440, height, !reducedMotion);
    };
    const schedule = () => {
      if (!pending) pending = window.requestAnimationFrame(applyMeasuredHeight);
    };

    const observer = new ResizeObserver(schedule);
    observer.observe(shell);
    // Measure immediately, then again once the expand transition has settled.
    schedule();
    const settle = window.setTimeout(schedule, 520);

    return () => {
      observer.disconnect();
      window.clearTimeout(settle);
      if (pending) window.cancelAnimationFrame(pending);
    };
  }, [state, diagnosticOpen, reducedMotion, isWakingUp]);

  // Click-through management for Electron desktop overlay
  useEffect(() => {
    if (!window.electronAPI || isWakingUp) return;
    if (isExpanded) {
      window.electronAPI.setIgnoreMouseEvents(false).catch(() => {});
    } else {
      // Collapsed: honor the user's lock. When locked, clicks pass to the
      // desktop and the HUD is hover-only; when unlocked it stays clickable.
      window.electronAPI.setIgnoreMouseEvents(clickThroughLocked, true).catch(() => {});
    }
  }, [isExpanded, isWakingUp, clickThroughLocked]);

  // Global hotkeys from Electron main process
  useEffect(() => {
    if (!window.electronAPI) return;
    return window.electronAPI.onStateTrigger((action) => {
      if (action === 'toggle-wake') toggle();
      if (action === 'toggle-click-through') setClickThroughPersisted(!clickThroughLocked);
    });
  }, [toggle, clickThroughLocked, setClickThroughPersisted]);

  // In-window shortcuts: Esc collapses, M toggles audio mute.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') collapse();
      else if (e.key.toLowerCase() === 'm' && state !== 'idle') {
        setControl({ audio_muted: !controls.audio_muted });
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [collapse, setControl, controls.audio_muted, state]);

  // Honest startup/failure copy: never imply live perception before a frame
  // actually arrives, and name the stage the engine reports.
  const statusMessage = (() => {
    if (mode === 'connecting') {
      const s = engineStatus?.state;
      if (s === 'starting') return 'Starting SINA — initializing camera and perception…';
      if (s === 'crashed') return 'Engine failed to start. Open diagnostics to see the error.';
      if (s === 'degraded') return 'Engine is restarting after an unexpected exit…';
      return 'Connecting to the SINA engine…';
    }
    if (mode === 'demo') return 'No engine connection — simulator data, not live telemetry.';
    if (mode === 'stale') return 'Telemetry is stale — values below are the last known frame.';
    return 'Waiting for telemetry...';
  })();

  const diagnostics: NotchDiagnostics = {
    state,
    linkMode: mode,
    endpoint: getTelemetryUrl(),
    reducedMotion,
    lastSeq: frame?.seq ?? null,
    frameAgeMs,
  };

  const handleCapsulePointerEnter = () => {
    // Locked idle HUD stays click-through: do not un-ignore on hover, or the
    // window would start swallowing desktop clicks after a stray mouse move.
    if (isElectron && !isExpanded && !clickThroughLocked) {
      window.electronAPI?.setIgnoreMouseEvents(false).catch(() => {});
    }
  };

  const hudElement = (
    <div
      ref={shellRef}
      className={`notch-island-shell ${isExpanded ? 'expanded' : ''} ${state === 'emergency_stop' ? 'emergency_stop' : ''}`}
      style={isWakingUp && isElectron ? { marginTop: '14px' } : undefined}
      onPointerEnter={handleCapsulePointerEnter}
    >
      <Notch
        state={state}
        onActivate={toggle}
        reducedMotion={reducedMotion}
        decision={decision}
        provenance={provenance}
        linkMode={mode}
        muted={controls.audio_muted}
      />
      {isExpanded && (
        <>
          <ExpandedPanel
            state={state}
            frame={frame}
            provenance={provenance}
            controls={controls}
            onControlChange={setControl}
            live={mode === 'live'}
            alerts={alerts}
            speaking={speaking}
            waveform={waveform}
            volume={volume}
            reducedMotion={reducedMotion}
            isExternalSource={isExternalSource}
            sourceLabel={frame?.source_label}
            statusMessage={statusMessage}
          />
          <div style={{ padding: '0 18px 14px 18px' }}>
            <StateIndicator
              diagnostics={diagnostics}
              onCollapse={collapse}
              onToggleDiagnostics={() => setDiagnosticOpen(!diagnosticOpen)}
              isDiagnosticOpen={diagnosticOpen}
              engineStatus={engineStatus}
              onRestartEngine={isElectron ? handleRestartEngine : undefined}
            />
          </div>
        </>
      )}
    </div>
  );

  // If running inside native Electron desktop app, render pure overlay without web chrome
  if (isElectron) {
    return (
      <>
        <AriaAnnouncer decision={decision} provenance={provenance} alertText={alerts[0]?.text} />
        {isWakingUp && <LiquidWakeOverlay onAnimationEnd={handleWakeEnd} reducedMotion={reducedMotion} />}
        {hudElement}
      </>
    );
  }

  // Web Browser / Vercel Mode: Complete ambient spatial environment with showcase controls
  return (
    <>
      <AriaAnnouncer decision={decision} provenance={provenance} alertText={alerts[0]?.text} />
      {isWakingUp && <LiquidWakeOverlay onAnimationEnd={handleWakeEnd} reducedMotion={reducedMotion} />}

      <div className="sina-web-layout">
        {/* Ambient Web Navbar */}
        <header className="sina-web-navbar">
          <div className="sina-web-brand">
            <span className="sina-web-brand-glow" />
            <span>SINA HUD</span>
            <span className="sina-web-badge">
              {mode === 'live' ? 'Live Bridge' : 'Spatial Simulator'}
            </span>
          </div>

          <div className="sina-web-actions">
            <button
              className={`sina-web-toggle-btn ${!isExpanded ? 'active' : ''}`}
              onClick={collapse}
              title="View collapsed capsule"
            >
              <Compass className="w-3.5 h-3.5" />
              <span>Capsule</span>
            </button>
            <button
              className={`sina-web-toggle-btn ${isExpanded ? 'active' : ''}`}
              onClick={expand}
              title="Expand full HUD"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Full HUD</span>
            </button>
            <button
              className="sina-web-toggle-btn"
              onClick={() => setControl({ audio_muted: !controls.audio_muted })}
              title={controls.audio_muted ? 'Unmute Spatial Audio' : 'Mute Spatial Audio'}
            >
              {controls.audio_muted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5 text-cream" />}
            </button>
          </div>
        </header>

        {/* Central HUD Slot */}
        <main className={`sina-hud-center-slot ${!isExpanded ? 'is-collapsed' : ''}`}>
          {hudElement}
        </main>

        {/* Ambient Showcase & Quick Scenario Controls */}
        <section className="sina-web-showcase">
          <div className="sina-showcase-card">
            <div className="sina-showcase-title">
              <Layers className="w-3.5 h-3.5 text-accent-blue" />
              <span>Ambient Spatial Perception</span>
            </div>
            <p className="sina-showcase-text">
              SINA (Smart Indoor Navigation Assistant) fuses real-time depth estimation, looming optical flow, and 3D binaural audio cues into an ambient, liquid-glass heads-up display.
            </p>

            <div className="sina-showcase-grid">
              <div className="sina-feature-pill">
                <strong><Waves className="inline w-3 h-3 mr-1" />Spatial Earcons</strong>
                <span>Directional 3D binaural alerts with Web Audio panner.</span>
              </div>
              <div className="sina-feature-pill">
                <strong><Eye className="inline w-3 h-3 mr-1" />Fused Perception</strong>
                <span>Monocular depth & optical flow collision estimation.</span>
              </div>
              <div className="sina-feature-pill">
                <strong><AlertOctagon className="inline w-3 h-3 mr-1" />Fast-Path STOP</strong>
                <span>Sub-15ms critical hazard brake override.</span>
              </div>
              <div className="sina-feature-pill">
                <strong><Monitor className="inline w-3 h-3 mr-1" />Desktop Overlay</strong>
                <span>Natively floats over Windows apps, IDEs & browsers.</span>
              </div>
            </div>
          </div>

          <div className="sina-showcase-card">
            <div className="sina-showcase-title">
              <Radio className="w-3.5 h-3.5 text-accent-terracotta" />
              <span>Test Scenarios & Telemetry Switcher</span>
            </div>
            <div className="sina-chips" style={{ marginTop: '8px' }}>
              {SCENARIOS.map((sc) => (
                <button
                  key={sc}
                  className={`sina-chip ${controls.scenario === sc ? 'active' : ''}`}
                  onClick={() => setControl({ scenario: sc })}
                >
                  {sc.replace(/_/g, ' ')}
                </button>
              ))}
            </div>
            <div style={{ marginTop: '12px', display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
              <span className="sina-cov">
                Source: <strong>{mode === 'live' ? 'Local Bridge (Port 8765)' : 'In-Browser Simulator'}</strong>
              </span>
              <span className="sina-cov">
                Depth Provider: <strong>{controls.depth_provider.toUpperCase()}</strong>
              </span>
              <span className="sina-cov">
                Status: <strong>{decision ?? 'IDLE'}</strong>
              </span>
            </div>
          </div>

          <div className="sina-showcase-card">
            <div className="sina-showcase-title">
              <Terminal className="w-3.5 h-3.5 text-cream" />
              <span>Launch Native Transparent Desktop Overlay</span>
            </div>
            <p className="sina-showcase-text">
              To experience the true frameless, transparent overlay floating directly over your Windows desktop, web browsers, and active workspace:
            </p>
            <pre style={{
              background: 'rgba(0,0,0,0.45)',
              padding: '10px 12px',
              borderRadius: '8px',
              fontSize: '11px',
              color: '#34d399',
              fontFamily: 'Consolas, monospace',
              marginTop: '8px',
              overflowX: 'auto',
            }}>
              python run_sina_notch.py
            </pre>
          </div>
        </section>
      </div>
    </>
  );
};

export default App;
