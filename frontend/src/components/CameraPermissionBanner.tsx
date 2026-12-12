/**
 * frontend/src/components/CameraPermissionBanner.tsx
 *
 * Displays a dismissible banner when camera access is unavailable, with
 * actionable guidance that matches the cause the engine actually reported.
 *
 * Dismissal is scoped to one failure: the banner remembers which failure was
 * dismissed (status + error code + retry count + hint) and reappears for any
 * different, later failure. Dismissing "no camera" never hides a subsequent
 * permission or driver error.
 *
 * Copy is deliberately specific: SINA captures with Python/OpenCV, so an
 * Electron/Chromium permission prompt does not grant capture access — only the
 * Windows camera privacy switch does.
 */

import React, { useState } from 'react';
import type { CameraState } from '../types/camera';
import { CAMERA_BRIDGE_ENDPOINT } from '../services/cameraDiagnostics';
import { GlassButton } from './liquid-glass';

interface CameraPermissionBannerProps {
  camera: CameraState;
  onRetry?: () => void;
}

const TROUBLESHOOT_URL =
  'https://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant/blob/main/docs/troubleshooting.md';

interface BannerCopy {
  title: string;
  message: string;
  retryable: boolean;
}

function bannerCopy(camera: CameraState): BannerCopy {
  const hint = camera.errorHint ?? camera.lastError;

  if (!camera.bridgeOnline) {
    return {
      title: 'Camera status unavailable',
      message:
        hint ??
        `The SINA engine is not reporting camera status at ${CAMERA_BRIDGE_ENDPOINT}. Live navigation is paused until the engine reconnects.`,
      retryable: true,
    };
  }

  switch (camera.errorCode) {
    case 'PERMISSION_DENIED':
      return {
        title: 'Windows is blocking camera access',
        message:
          hint ??
          'Open Settings > Privacy & security > Camera, enable "Camera access" and "Let apps access your camera", then retry. SINA captures with Python/OpenCV, so an app-level prompt alone does not grant capture access.',
        retryable: true,
      };
    case 'DEVICE_BUSY':
      return {
        title: 'Camera is in use',
        message:
          hint ??
          'Another application is holding the camera. Close it (video call, browser tab, OBS), then retry.',
        retryable: true,
      };
    case 'DEVICE_NOT_FOUND':
      return {
        title: 'No camera detected',
        message:
          hint ??
          'Connect a USB webcam or OAK-D Lite, then retry. Windows lists connected cameras under Settings > Bluetooth & devices > Cameras.',
        retryable: true,
      };
    case 'UNSUPPORTED_RESOLUTION':
      return {
        title: 'Camera mode not accepted',
        message:
          hint ??
          'The camera opened but returned no frames at the requested or fallback resolution.',
        retryable: true,
      };
    case 'DRIVER_ERROR':
      return {
        title: 'Camera driver error',
        message:
          hint ??
          'The camera opened but frame capture failed. Reinstall or update the camera driver, then retry.',
        retryable: true,
      };
    case 'CV2_MISSING':
      return {
        title: 'OpenCV is missing',
        message:
          hint ??
          'The engine cannot open any camera without OpenCV. Install it with: pip install opencv-python',
        retryable: false,
      };
    default:
      break;
  }

  if (camera.status === 'ERROR') {
    return {
      title: 'Camera error',
      message: hint ?? 'The camera stopped unexpectedly.',
      retryable: true,
    };
  }

  return {
    title: 'No camera detected',
    message:
      hint ??
      'Connect a USB webcam or OAK-D Lite to enable live navigation. Without a camera SINA does not assess the path.',
    retryable: true,
  };
}

export const CameraPermissionBanner: React.FC<CameraPermissionBannerProps> = ({
  camera,
  onRetry,
}) => {
  // Identity of the failure currently on screen. A dismissal only applies to
  // this exact failure, so a later unrelated failure shows the banner again.
  const failureKey = [
    camera.bridgeOnline ? 'online' : 'offline',
    camera.status,
    camera.errorCode ?? '',
    camera.errorHint ?? '',
    String(camera.retryCount),
  ].join('|');
  const [dismissedKey, setDismissedKey] = useState<string | null>(null);

  if (dismissedKey === failureKey) return null;
  // The browser simulator has no engine by design; there is no camera fault to
  // report and no retry that could fix it.
  if (camera.environment === 'browser') return null;
  if (camera.bridgeOnline && (camera.status === 'CONNECTED' || camera.status === 'SIMULATED')) {
    return null;
  }

  const copy = bannerCopy(camera);
  const isError = camera.status === 'ERROR' || !camera.bridgeOnline;

  // Direct route to the Windows switch that actually gates Python/OpenCV
  // capture. Fixed destination, opened by the main process; hidden in a plain
  // browser where no Electron bridge exists.
  const canOpenCameraSettings =
    typeof window !== 'undefined' &&
    typeof window.electronAPI?.openCameraSettings === 'function' &&
    ['PERMISSION_DENIED', 'DEVICE_BUSY', 'DEVICE_UNAVAILABLE'].includes(
      camera.errorCode ?? '',
    );

  return (
    <div
      role="alert"
      aria-live="polite"
      className={`camera-permission-banner${isError ? ' camera-permission-banner--error' : ''}`}
    >
      <div className="camera-permission-banner__icon" aria-hidden="true">
        {isError ? '⚠' : '📷'}
      </div>

      <div className="camera-permission-banner__body">
        <strong className="camera-permission-banner__title">{copy.title}</strong>
        <p className="camera-permission-banner__message">{copy.message}</p>
        {camera.retryCount > 0 && (
          <p className="camera-permission-banner__retry-info">
            Reconnect attempt {camera.retryCount} of 3
          </p>
        )}
        {camera.availableDevices.length > 0 && camera.status !== 'CONNECTED' && (
          <p className="camera-permission-banner__retry-info">
            Detected camera index{camera.availableDevices.length > 1 ? 'es' : ''}:{' '}
            {camera.availableDevices.join(', ')}
          </p>
        )}
      </div>

      <div className="camera-permission-banner__actions">
        {canOpenCameraSettings && (
          <button
            className="camera-permission-banner__btn camera-permission-banner__btn--secondary"
            onClick={() => {
              void window.electronAPI?.openCameraSettings?.();
            }}
            type="button"
          >
            Camera settings
          </button>
        )}
        {copy.retryable && onRetry && (
          <GlassButton
            size="sm"
            material="tinted"
            className="bg-[#1e3a5f] text-[#FFFDF9]"
            pull={false}
            onClick={onRetry}
            type="button"
          >
            Retry
          </GlassButton>
        )}
        <GlassButton
          size="sm"
          material="tinted"
          pull={false}
          className="bg-[#33302c] text-[#FFFDF9]"
          asChild
        >
          <a href={TROUBLESHOOT_URL} target="_blank" rel="noopener noreferrer">
            Help
          </a>
        </GlassButton>
        <button
          className="camera-permission-banner__btn camera-permission-banner__btn--dismiss"
          onClick={() => setDismissedKey(failureKey)}
          aria-label="Dismiss camera banner"
          type="button"
        >
          ✕
        </button>
      </div>
    </div>
  );
};

export default CameraPermissionBanner;
