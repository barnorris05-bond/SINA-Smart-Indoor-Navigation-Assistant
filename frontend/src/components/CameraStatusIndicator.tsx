/**
 * frontend/src/components/CameraStatusIndicator.tsx
 *
 * Liquid-glass HUD badge showing camera backend and connection status.
 * Rendered inside the collapsed notch pill; expands with FPS on hover.
 *
 * Visual states:
 *   CONNECTED    — green dot + backend label (OAK-D / USB) + capture FPS
 *   DISCONNECTED — amber dot + "No camera"
 *   ERROR        — red dot + "Camera error"
 *   SIMULATED    — blue dot + "Simulated"
 *   bridge down  — dim dot + "Camera offline" (the engine is not reporting,
 *                  so no camera state can be trusted)
 */

import React from 'react';
import type { CameraState, CameraBackend, CameraStatus } from '../types/camera';

interface CameraStatusIndicatorProps {
  camera: CameraState;
  compact?: boolean;
}

const BACKEND_LABEL: Record<CameraBackend, string> = {
  oak: 'OAK-D',
  usb: 'USB',
  none: 'None',
};

const STATUS_DOT_CLASS: Record<CameraStatus, string> = {
  CONNECTED: 'camera-status-dot--connected',
  DISCONNECTED: 'camera-status-dot--disconnected',
  ERROR: 'camera-status-dot--error',
  SIMULATED: 'camera-status-dot--simulated',
};

const STATUS_LABEL: Record<CameraStatus, string> = {
  CONNECTED: 'Camera',
  DISCONNECTED: 'No camera',
  ERROR: 'Camera error',
  SIMULATED: 'Simulated',
};

export const CameraStatusIndicator: React.FC<CameraStatusIndicatorProps> = ({
  camera,
  compact = false,
}) => {
  const offline = !camera.bridgeOnline;
  const dotClass = offline
    ? 'camera-status-dot--offline'
    : STATUS_DOT_CLASS[camera.status];
  const statusLabel = offline ? 'Camera offline' : STATUS_LABEL[camera.status];

  const label =
    !offline && camera.status === 'CONNECTED'
      ? `${statusLabel} · ${BACKEND_LABEL[camera.backend]}`
      : statusLabel;

  const fps =
    !offline && camera.status === 'CONNECTED' && camera.fpsCapture != null
      ? `${camera.fpsCapture.toFixed(0)} fps`
      : null;

  // Which capture backend actually delivered frames, and at what mode. Shown
  // in the tooltip so a fallback (MSMF → DirectShow) is visible without
  // lengthening the pill.
  const captureDetail =
    !offline && camera.status === 'CONNECTED'
      ? [
          camera.backendName,
          camera.resolution ? `${camera.resolution[0]}×${camera.resolution[1]}` : null,
          camera.negotiatedFps ? `${camera.negotiatedFps.toFixed(0)} fps negotiated` : null,
        ]
          .filter(Boolean)
          .join(' · ')
      : null;

  const title = offline
    ? (camera.lastError ?? 'Camera bridge offline')
    : (camera.errorHint ?? camera.lastError ?? [label, captureDetail].filter(Boolean).join(' · '));

  return (
    <div
      className={`camera-status-indicator${compact ? ' compact' : ''}${offline ? ' offline' : ''}`}
      title={title}
      aria-label={`Camera: ${label}${fps ? `, ${fps}` : ''}${captureDetail ? `, ${captureDetail}` : ''}`}
    >
      <span className={`camera-status-dot ${dotClass}`} aria-hidden="true" />
      <span className="camera-status-label">{label}</span>
      {fps && <span className="camera-status-fps">{fps}</span>}
    </div>
  );
};

export default CameraStatusIndicator;
