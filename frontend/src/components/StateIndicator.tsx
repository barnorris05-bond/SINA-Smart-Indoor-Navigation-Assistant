import React from 'react';
import type { Decision, EngineStatus, NotchDiagnostics, Provenance } from '../types/notch';
import { ChevronDown, ChevronUp, Info, RefreshCw } from 'lucide-react';
import { GlassButton } from './liquid-glass';

export const DECISION_LABEL: Record<Decision, string> = {
  CONTINUE: 'Continue',
  SLOW_DOWN: 'Slow down',
  MOVE_LEFT: 'Move left',
  MOVE_RIGHT: 'Move right',
  STOP: 'Stop',
};

const PROVENANCE_HINT: Record<Provenance, string> = {
  MEASURED: 'Depth measured by the camera',
  SIMULATED: 'Synthetic depth (mock provider)',
  ESTIMATED: 'Estimated depth (monocular model)',
  UNAVAILABLE: 'No depth data available',
  STALE: 'No fresh frame from the backend',
};

export const DecisionPill: React.FC<{ decision: Decision | null; compact?: boolean }> = ({
  decision,
  compact = false,
}) => (
  <span className={`sina-decision-pill dec-${decision ?? 'NONE'} ${compact ? 'compact' : ''}`}>
    {decision ? DECISION_LABEL[decision] : 'Waiting'}
  </span>
);

export const ProvenanceBadge: React.FC<{ provenance: Provenance | null }> = ({ provenance }) =>
  provenance ? (
    <span className={`sina-prov prov-${provenance}`} title={PROVENANCE_HINT[provenance]}>
      {provenance}
    </span>
  ) : null;

interface DiagnosticsBarProps {
  diagnostics: NotchDiagnostics;
  onCollapse: () => void;
  onToggleDiagnostics: () => void;
  isDiagnosticOpen: boolean;
  engineStatus?: EngineStatus | null;
  onRestartEngine?: () => void;
}

export const StateIndicator: React.FC<DiagnosticsBarProps> = ({
  diagnostics,
  onCollapse,
  onToggleDiagnostics,
  isDiagnosticOpen,
  engineStatus,
  onRestartEngine,
}) => (
  <div className="state-indicator-root">
    <div className="controls-row">
      <button className="micro-pill-btn info-btn" onClick={onToggleDiagnostics} title="Toggle diagnostics">
        <Info className="w-3.5 h-3.5" />
        <span>HUD Info</span>
        <ChevronDown className={`w-3 h-3 chevron ${isDiagnosticOpen ? 'open' : ''}`} />
      </button>
      <button className="micro-pill-btn reset-btn" onClick={onCollapse} title="Collapse (Esc)">
        <ChevronUp className="w-3.5 h-3.5" />
      </button>
    </div>

    {isDiagnosticOpen && (
      <div className="diagnostics-drawer">
        <div className="diagnostic-item">
          <span className="diag-label">Link:</span>
          <span className={`diag-value ${diagnostics.linkMode === 'live' ? 'granted' : diagnostics.linkMode === 'stale' ? 'dormant' : 'dormant'}`}>
            {diagnostics.linkMode === 'live'
              ? 'Live (SINA bridge)'
              : diagnostics.linkMode === 'stale'
                ? 'Stale / Disconnected'
                : diagnostics.linkMode === 'demo'
                  ? 'Standalone demo'
                  : 'Connecting...'}
          </span>
        </div>
        {engineStatus && (
          <div className="diagnostic-item">
            <span className="diag-label">Engine:</span>
            <span className={`diag-value ${engineStatus.state === 'healthy' ? 'granted' : engineStatus.state === 'crashed' ? 'dormant' : 'highlight'}`}>
              {engineStatus.state}
              {engineStatus.pid ? ` (PID: ${engineStatus.pid})` : engineStatus.isExternal ? ' (External)' : ''}
            </span>
          </div>
        )}
        <div className="diagnostic-item">
          <span className="diag-label">Endpoint:</span>
          <span className="diag-value" style={{ fontSize: '9px' }}>{diagnostics.endpoint}</span>
        </div>
        <div className="diagnostic-item">
          <span className="diag-label">Frame:</span>
          <span className="diag-value">
            {diagnostics.lastSeq ?? '-'}
            {diagnostics.frameAgeMs !== null ? ` (${Math.round(diagnostics.frameAgeMs)} ms ago)` : ''}
          </span>
        </div>
        <div className="diagnostic-item">
          <span className="diag-label">State:</span>
          <span className="diag-value highlight">{diagnostics.state}</span>
        </div>
        <div className="diagnostic-item">
          <span className="diag-label">Motion:</span>
          <span className="diag-value">{diagnostics.reducedMotion ? 'Reduced' : 'Full'}</span>
        </div>
        <div className="diagnostic-note">
          {diagnostics.linkMode === 'live'
            ? 'Streaming frames from the SINA Python pipeline.'
            : 'Simulated telemetry. Start SINA with --telemetry-port 8765 for live data.'}
        </div>
        {typeof window !== 'undefined' && !!window.electronAPI && (
          <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
            {onRestartEngine && (
              <GlassButton
                size="sm"
                className="w-full"
                icon={<RefreshCw />}
                iconPosition="start"
                pull={false}
                onClick={onRestartEngine}
                title="Restart Python Perception Engine"
              >
                Restart Engine
              </GlassButton>
            )}
            <div style={{ display: 'flex', gap: '6px' }}>
              <button
                className="micro-pill-btn"
                style={{ flex: 1, justifyContent: 'center' }}
                onClick={() => window.electronAPI?.minimizeApp?.()}
                title="Minimize HUD"
              >
                Minimize
              </button>
              <button
                className="micro-pill-btn"
                style={{ flex: 1, justifyContent: 'center', borderColor: 'var(--border-emergency)' }}
                onClick={() => window.electronAPI?.closeApp()}
                title="Quit SINA Notch"
              >
                Quit
              </button>
            </div>
          </div>
        )}
      </div>
    )}
  </div>
);
