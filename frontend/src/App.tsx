import React, { useCallback, useEffect, useState } from 'react';
import { useNotchState } from './hooks/useNotchState';
import { useReducedMotion } from './hooks/useReducedMotion';
import { useBackendTelemetry } from './hooks/useBackendTelemetry';
import { useAlertWaveform } from './hooks/useAlertWaveform';
import { useWakeLock } from './hooks/useWakeLock';
import { useSpatialAudio } from './hooks/useSpatialAudio';
import { getTelemetryUrl } from './services/backendApi';
import { Notch } from './components/Notch';
import { ExpandedPanel } from './components/ExpandedPanel';
import { StateIndicator } from './components/StateIndicator';
import { LiquidWakeOverlay } from './components/LiquidWakeOverlay';
import { AriaAnnouncer } from './components/AriaAnnouncer';
import type { NotchDiagnostics } from './types/notch';
import './styles/notch.css';
import './styles/sina.css';

export const App: React.FC = () => {
  const { mode, frame, provenance, alerts, controls, setControl, frameAgeMs, isExternalSource } = useBackendTelemetry();
  const decision = frame?.decision ?? null;
  const primaryObstacle = frame?.obstacles?.[0];
  const primaryRegion = primaryObstacle?.region ?? 'CENTER';
  const { state, diagnosticOpen, setDiagnosticOpen, toggle, collapse } = useNotchState(decision);
  const reducedMotion = useReducedMotion();
  const { speaking, waveform, volume } = useAlertWaveform(alerts[0], controls.audio_muted);

  // Screen Wake Lock & Earcon-first Spatial Audio
  useWakeLock(mode === 'live' || mode === 'stale');
  useSpatialAudio(decision, primaryRegion, controls.audio_muted);

  const [isWakingUp, setIsWakingUp] = useState(true);

  useEffect(() => {
    window.electronAPI?.enterWakeOverlay().catch(() => {});
  }, []);

  const handleWakeEnd = useCallback(() => {
    setIsWakingUp(false);
    window.electronAPI?.exitWakeOverlay().catch(() => {});
  }, []);

  const isExpanded = state !== 'idle' && !isWakingUp;

  // Resize the native window to match the UI state.
  useEffect(() => {
    if (!window.electronAPI || isWakingUp) return;
    if (state === 'idle') {
      window.electronAPI.resizeWindow(224, 48, !reducedMotion);
    } else {
      window.electronAPI.resizeWindow(440, diagnosticOpen ? 800 : 640, !reducedMotion);
    }
  }, [state, diagnosticOpen, reducedMotion, isWakingUp]);

  // Click-through: pass events to windows below when collapsed; capture them when expanded.
  useEffect(() => {
    if (!window.electronAPI || isWakingUp) return;
    if (!isExpanded) {
      window.electronAPI.setIgnoreMouseEvents(true, true).catch(() => {});
    } else {
      window.electronAPI.setIgnoreMouseEvents(false).catch(() => {});
    }
  }, [isExpanded, isWakingUp]);

  // Global hotkey from the Electron main process.
  useEffect(() => {
    if (!window.electronAPI) return;
    return window.electronAPI.onStateTrigger((action) => {
      if (action === 'toggle-wake') toggle();
    });
  }, [toggle]);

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

  const diagnostics: NotchDiagnostics = {
    state,
    linkMode: mode,
    endpoint: getTelemetryUrl(),
    reducedMotion,
    lastSeq: frame?.seq ?? null,
    frameAgeMs,
  };

  return (
    <>
      <AriaAnnouncer decision={decision} provenance={provenance} alertText={alerts[0]?.text} />
      {isWakingUp && <LiquidWakeOverlay onAnimationEnd={handleWakeEnd} reducedMotion={reducedMotion} />}
      <div
        className={`notch-island-shell ${isExpanded ? 'expanded' : ''} ${state === 'emergency_stop' ? 'emergency_stop' : ''}`}
        style={isWakingUp ? { marginTop: '14px' } : undefined}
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
            />
            <div style={{ padding: '0 18px 14px 18px' }}>
              <StateIndicator
                diagnostics={diagnostics}
                onCollapse={collapse}
                onToggleDiagnostics={() => setDiagnosticOpen(!diagnosticOpen)}
                isDiagnosticOpen={diagnosticOpen}
              />
            </div>
          </>
        )}
      </div>
    </>
  );
};
export default App;
