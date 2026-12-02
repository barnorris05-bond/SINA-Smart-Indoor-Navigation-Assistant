import path from 'path';
import { fileURLToPath } from 'url';

function isLoopback(hostname: string): boolean {
  return hostname === 'localhost' || hostname === '127.0.0.1' || hostname === '[::1]';
}

function sameFilePath(left: string, right: string): boolean {
  const resolvedLeft = path.resolve(left);
  const resolvedRight = path.resolve(right);
  return process.platform === 'win32'
    ? resolvedLeft.toLowerCase() === resolvedRight.toLowerCase()
    : resolvedLeft === resolvedRight;
}

export function isTrustedRendererUrl(candidateUrl: string, trustedUrl: string): boolean {
  try {
    const candidate = new URL(candidateUrl);
    const trusted = new URL(trustedUrl);
    if (candidate.username || candidate.password) return false;

    if (trusted.protocol === 'file:') {
      return candidate.protocol === 'file:' &&
        !candidate.search && !candidate.hash &&
        sameFilePath(fileURLToPath(candidate), fileURLToPath(trusted));
    }

    return trusted.protocol === 'http:' &&
      isLoopback(trusted.hostname) &&
      candidate.protocol === 'http:' &&
      candidate.origin === trusted.origin &&
      candidate.pathname === trusted.pathname &&
      candidate.search === trusted.search &&
      candidate.hash === trusted.hash;
  } catch {
    return false;
  }
}

/**
 * Structural views of the Electron objects the IPC guard inspects. Kept
 * minimal so the guard can be exercised with injected fake senders/frames in
 * tests; real Electron objects satisfy them structurally.
 */
export interface IpcSenderFrame {
  readonly url: string;
}

export interface IpcWebContents {
  readonly id: number;
  readonly mainFrame: IpcSenderFrame | null;
}

export interface IpcInvokeEventLike {
  readonly sender: IpcWebContents;
  readonly senderFrame: IpcSenderFrame | null;
}

export interface IpcWindowLike {
  isDestroyed(): boolean;
  readonly webContents: IpcWebContents;
}

/**
 * True only when an ipcMain event comes from the one window this process owns,
 * from its main frame (never a subframe), while that window is alive and its
 * frame URL is still the trusted renderer entry point.
 */
export function isTrustedIpcSender(
  event: IpcInvokeEventLike,
  window: IpcWindowLike | null,
  trustedRendererUrl: string | null
): boolean {
  if (!window || window.isDestroyed()) return false;
  if (event.sender !== window.webContents) return false;
  const senderFrame = event.senderFrame;
  if (!senderFrame || senderFrame !== window.webContents.mainFrame) return false;
  if (!trustedRendererUrl) return false;
  return isTrustedRendererUrl(senderFrame.url, trustedRendererUrl);
}

export function isAllowedExternalUrl(rawUrl: string): boolean {
  try {
    const url = new URL(rawUrl);
    const releasePath = '/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant/releases';
    return url.protocol === 'https:' &&
      url.hostname === 'github.com' &&
      !url.username &&
      !url.password &&
      (url.pathname === releasePath || url.pathname.startsWith(`${releasePath}/`));
  } catch {
    return false;
  }
}
