import React, { useRef, useState } from 'react';
import type { Decision, LinkMode, NotchState, Provenance } from '../types/notch';
import { Volume2, VolumeX } from 'lucide-react';
import { DecisionPill } from './StateIndicator';
import type { CameraState } from '../types/camera';

interface NotchProps {
  state: NotchState;
  onActivate: () => void;
  reducedMotion: boolean;
  decision: Decision | null;
  provenance: Provenance | null;
  linkMode: LinkMode;
  muted: boolean;
  camera?: CameraState | null;
}

export const Notch: React.FC<NotchProps> = ({
  state, onActivate, reducedMotion, decision, provenance, linkMode, muted,
  camera,
}) => {
  const notchRef = useRef<HTMLDivElement | null>(null);
  const [mousePos, setMousePos] = useState({ x: 50, y: 50 });

  const handlePointerMove = (e: React.PointerEvent) => {
    if (!notchRef.current) return;
    const rect = notchRef.current.getBoundingClientRect();
    setMousePos({
      x: ((e.clientX - rect.left) / rect.width) * 100,
      y: ((e.clientY - rect.top) / rect.height) * 100,
    });
  };

  const isIdle = state === 'idle';
  // A collapsed pill has no room for a badge, but a camera that is
  // missing or failing must still be visible at a glance.
  // The browser simulator has no engine, so a missing bridge is expected there
  // and must not raise a hardware alert in the collapsed pill.
  const cameraAlert =
    camera != null &&
    camera.environment !== 'browser' &&
    (!camera.bridgeOnline || camera.status === 'ERROR');
  const degraded = provenance === 'STALE' || provenance === 'UNAVAILABLE';

  return (
    <div
      ref={notchRef}
      className={`notch-capsule ${state} ${reducedMotion ? 'reduced-motion' : ''}`}
      onPointerMove={handlePointerMove}
      onClick={isIdle ? onActivate : undefined}
      style={{ '--mouse-x': `${mousePos.x}%`, '--mouse-y': `${mousePos.y}%` } as React.CSSProperties}
      role="button"
      tabIndex={0}
      aria-label="SINA navigation notch"
      onKeyDown={(e: React.KeyboardEvent) => {
        if (isIdle && (e.key === 'Enter' || e.key === ' ')) onActivate();
      }}
    >
      <div className="notch-specular-highlight" />
      <div className="notch-content-compact">
        <div className="notch-emblem">
          <span className={`notch-dot connection-dot ${linkMode === 'live' ? 'connected' : 'offline'}`}
            title={linkMode === 'live' ? 'Live SINA telemetry' : 'Standalone demo telemetry'} />
          {degraded && <span className="notch-dot camera-dot" title={`Depth: ${provenance}`} />}
          {cameraAlert && (
            <span
              className="notch-dot camera-alert-dot"
              title={camera?.errorHint ?? camera?.lastError ?? 'Camera unavailable'}
            />
          )}
        </div>
        <div className="notch-status-text">
          <span className="notch-brand">SINA</span>
          <DecisionPill decision={decision} compact />
        </div>
        <div className="notch-action-indicator">
          {muted ? <VolumeX className="w-3.5 h-3.5 text-cream" /> : <Volume2 className="w-3.5 h-3.5 text-cream" />}
        </div>
      </div>
    </div>
  );
};
