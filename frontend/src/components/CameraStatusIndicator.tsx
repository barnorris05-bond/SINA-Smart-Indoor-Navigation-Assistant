/**
 * frontend/src/components/CameraStatusIndicator.tsx
 *
 * Liquid-glass HUD badge showing camera backend and connection status.
 * Rendered at the top of the expanded diagnostics panel. The collapsed pill
 * has no room for a badge; it only shows an alert dot when the camera is in
 * error or the bridge is offline (see Notch.tsx).
 *
 * Visual states:
 *   CONNECTED    — green dot + backend label (OAK-D / USB) + capture FPS
 *   DISCONNECTED — amber dot + "No camera"
 *   ERROR        — red dot + "Camera error"
 *   SIMULATED    — blue dot + "Simulated"
 *   bridge down  — dim dot + "Camera offline" (the engine is not reporting,
 *                  so no camera state can be trusted)
 *
 * The state itself comes from describeLiveCamera, the same selector the
 * expanded diagnostics panel uses, so the two surfaces cannot disagree.
 */

import React from 'react';
import { describeLiveCamera } from '../services/cameraDiagnostics';
import type { CameraStatusToken } from '../services/cameraDiagnostics';
import type { CameraState } from '../types/camera';

interface CameraStatusIndicatorProps {
  camera: CameraState;
  compact?: boolean;
}

const STATUS_DOT_CLASS: Record<Exclude<CameraStatusToken, 'UNKNOWN'>, string> = {
  CONNECTED: 'camera-status-dot--connected',
  DISCONNECTED: 'camera-status-dot--disconnected',
  ERROR: 'camera-status-dot--error',
  SIMULATED: 'camera-status-dot--simulated',
};

export const CameraStatusIndicator: React.FC<CameraStatusIndicatorProps> = ({
  camera,
  compact = false,
}) => {
  const live = describeLiveCamera(camera);
  // Only UNKNOWN means "no trustworthy status". The browser simulator reports
  // SIMULATED on purpose and gets the simulated dot, not the offline one.
  const offline = live.token === 'UNKNOWN';
  const dotClass = live.token === 'UNKNOWN'
    ? 'camera-status-dot--offline'
    : STATUS_DOT_CLASS[live.token];

  // A fallback capture backend (MSMF → DirectShow) stays visible in the
  // tooltip without lengthening the pill.
  const title = offline
    ? (live.detail ?? 'Camera bridge offline')
    : [live.label, live.detail].filter(Boolean).join(' · ');

  return (
    <div
      className={`camera-status-indicator${compact ? ' compact' : ''}${offline ? ' offline' : ''}`}
      title={title}
      aria-label={`Camera: ${live.label}${live.fps ? `, ${live.fps.toFixed(0)} fps` : ''}${live.detail ? `, ${live.detail}` : ''}`}
    >
      <span className={`camera-status-dot ${dotClass}`} aria-hidden="true" />
      <span className="camera-status-label">{live.label}</span>
      {!offline && live.token === 'CONNECTED' && live.fps != null && (
        <span className="camera-status-fps">{live.fps.toFixed(0)} fps</span>
      )}
    </div>
  );
};

export default CameraStatusIndicator;
