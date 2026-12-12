import React from 'react';
import type {
  AlertEntry, Controls, Obstacle, NotchState, Provenance, Region, TelemetryFrame,
} from '../types/notch';
import { VoiceOrb } from './VoiceOrb';
import { Waveform } from './Waveform';
import { ContextSelection } from './ContextSelection';
import { DecisionPill, ProvenanceBadge } from './StateIndicator';
import { CameraStatusIndicator } from './CameraStatusIndicator';
import { CameraPermissionBanner } from './CameraPermissionBanner';
import { GlassCard } from './liquid-glass';
import type { CameraState } from '../types/camera';
import { describeLastFrameCamera, describeLiveCamera } from '../services/cameraDiagnostics';

interface Props {
  state: NotchState;
  frame: TelemetryFrame | null;
  provenance: Provenance | null;
  controls: Controls;
  onControlChange: (patch: Partial<Controls>) => void;
  live: boolean;
  alerts: AlertEntry[];
  speaking: boolean;
  waveform: number[];
  volume: number;
  reducedMotion: boolean;
  isExternalSource: boolean;
  sourceLabel?: string | null;
  statusMessage?: string;
  camera?: CameraState | null;
  onRetryCamera?: () => void;
}

const REGIONS: Region[] = ['LEFT', 'CENTER', 'RIGHT'];

function danger(d: number | null): string {
  if (d === null) return 'none';
  if (d < 1.0) return 'danger';
  if (d < 2.0) return 'warn';
  if (d < 3.0) return 'caution';
  return 'ok';
}

const fmtTime = (ts: number) =>
  new Date(ts * 1000).toLocaleTimeString([], { hour12: false });

export const ExpandedPanel: React.FC<Props> = ({
  state, frame, provenance, controls, onControlChange, live, alerts,
  speaking, waveform, volume, reducedMotion, isExternalSource, sourceLabel,
  statusMessage = 'Waiting for telemetry...', camera, onRetryCamera,
}) => {
  const obstacles: Obstacle[] = frame?.obstacles ?? [];
  // Live device state comes from the camera IPC bridge — the same source (and
  // staleness rule) as the compact HUD chip. The frame's own camera_status is
  // capture-time history and is labelled as such next to it.
  const liveCamera = describeLiveCamera(camera);
  const lastFrameCamera = describeLastFrameCamera(frame);
  const nearestByRegion = (r: Region): number | null => {
    const ds = obstacles
      .filter((o) => o.region === r)
      .map((o) => o.distance_m)
      .filter((distance): distance is number =>
        typeof distance === 'number' && Number.isFinite(distance));
    return ds.length ? Math.min(...ds) : null;
  };
  const sorted = [...obstacles]
    .sort((a, b) =>
      (a.distance_m ?? Number.POSITIVE_INFINITY) -
      (b.distance_m ?? Number.POSITIVE_INFINITY))
    .slice(0, 4);
  const coverageLabel = frame?.provenance === 'SIMULATED'
    ? 'synthetic depth coverage'
    : frame?.provenance === 'STALE'
      ? 'last-frame coverage (stale)'
      : 'depth coverage';

  return (
    <div className="expanded-content-wrapper sina-panel">
      {camera && (
        <div className="camera-hud-row">
          <CameraStatusIndicator camera={camera} />
        </div>
      )}
      {camera && <CameraPermissionBanner camera={camera} onRetry={onRetryCamera} />}
      <div className="orb-row">
        <div className="voice-orb-container">
          <VoiceOrb state={state} volume={volume} isAudioReactive={speaking} reducedMotion={reducedMotion} />
        </div>
        <div className="voice-status-column">
          <div className="sina-head-row">
            <DecisionPill decision={frame?.decision ?? null} />
            <ProvenanceBadge provenance={provenance} />
          </div>
          <p className="sina-reason">{frame ? frame.reason : statusMessage}</p>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
            <span className="sina-cov" title={liveCamera.detail ?? undefined}>
              Live camera: {liveCamera.token}
            </span>
            {lastFrameCamera && (
              <span
                className="sina-cov"
                style={{ opacity: 0.85 }}
                title="Capture-time camera state, not the live state"
              >
                {lastFrameCamera.text}
              </span>
            )}
          </div>
          {frame && (
            <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
              {frame.provenance === 'UNAVAILABLE' ? (
                <span className="sina-cov">depth unavailable</span>
              ) : (
                <span className="sina-cov">{coverageLabel} {Math.round(frame.coverage * 100)}%</span>
              )}
              {frame.fps !== undefined && frame.fps > 0 && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>{frame.fps} fps</span>
              )}
              {frame.detector_model && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>det: {frame.detector_model}</span>
              )}
              {frame.detector_provenance && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>
                  detection: {frame.detector_provenance} / {frame.detection_status ?? 'unknown'}
                </span>
              )}
              {frame.depth_provenance && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>depth: {frame.depth_provenance}</span>
              )}
              {frame.engine_status && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>engine: {frame.engine_status}</span>
              )}
              {frame.model_status && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>model: {frame.model_status}</span>
              )}
              {frame.camera_source && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>{frame.camera_source}</span>
              )}
              {frame.inference_ms !== undefined && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>
                  inference: {frame.inference_ms.toFixed(1)} ms
                </span>
              )}
              {frame.processing_ms !== undefined && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>
                  processing: {frame.processing_ms.toFixed(1)} ms
                </span>
              )}
              {frame.dropped_frames !== undefined && frame.dropped_frames > 0 && (
                <span className="sina-cov" style={{ opacity: 0.85 }}>
                  dropped frames: {frame.dropped_frames}
                </span>
              )}
            </div>
          )}
        </div>
      </div>

      <Waveform waveform={waveform} isListening={speaking} reducedMotion={reducedMotion} />

      <div className="sina-lanes">
        {REGIONS.map((r) => {
          const d = nearestByRegion(r);
          return (
            <div key={r} className={`sina-lane lane-${danger(d)}`}>
              <span className="sina-lane-name">{r}</span>
              <span className="sina-lane-dist">{d === null ? '-' : `${d.toFixed(1)} m`}</span>
            </div>
          );
        })}
      </div>

      <div className="sina-obstacles">
        {sorted.length === 0 ? (
          <div className="sina-empty">No tracked obstacles</div>
        ) : (
          sorted.map((o) => (
            <div key={o.id} className="sina-obstacle-row">
              <span className="sina-obs-id">#{o.id}</span>
              <span className="sina-obs-label">{o.label}</span>
              <span className="sina-obs-region">{o.region}</span>
              {o.confidence !== undefined && (
                <span className="sina-obs-region">{Math.round(o.confidence * 100)}%</span>
              )}
              <span className="sina-obs-dist">
                {o.distance_m === undefined
                  ? `distance unavailable (${o.distance_provenance ?? 'UNAVAILABLE'})`
                  : `${o.distance_m.toFixed(2)} m`}
                {o.distance_m !== undefined && o.distance_provenance && o.distance_provenance !== 'MEASURED'
                  ? ` (${o.distance_provenance === 'ESTIMATED' ? 'EST' : o.distance_provenance === 'SIMULATED' ? 'SIM' : o.distance_provenance})`
                  : ''}
              </span>
              <span className={`sina-obs-close ${o.closing_mps > 0.05 ? 'closing' : ''}`}>
                {o.closing_mps > 0.05 ? `${o.closing_mps.toFixed(2)} m/s` : 'static'}
              </span>
            </div>
          ))
        )}
      </div>

      <GlassCard className="rounded-[16px] p-3" tint={0.35} blur={4}>
        <div className="sina-alerts" aria-live="polite">
          <div className="sina-section-label">Spoken alerts</div>
          {alerts.length === 0 ? (
            <div className="sina-empty">{controls.audio_muted ? 'Audio muted' : 'No alerts yet'}</div>
          ) : (
            alerts.slice(0, 4).map((a) => (
              <div key={a.id} className={`sina-alert-row dec-${a.decision}`}>
                <span className="sina-alert-time">{fmtTime(a.ts)}</span>
                <span>{a.text}</span>
              </div>
            ))
          )}
        </div>
      </GlassCard>

      <ContextSelection controls={controls} onChange={onControlChange} live={live} isExternalSource={isExternalSource} sourceLabel={sourceLabel} />
    </div>
  );
};
