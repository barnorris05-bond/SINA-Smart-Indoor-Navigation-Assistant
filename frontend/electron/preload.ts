import { contextBridge, ipcRenderer } from 'electron';
import type { ElectronAPI } from '../src/types/notch';

const electronAPI: ElectronAPI = {
  resizeWindow: (width: number, height: number, animated = true) => {
    return ipcRenderer.invoke('notch:resize', { width, height, animated });
  },
  setIgnoreMouseEvents: (ignore: boolean, forward = false) => {
    return ipcRenderer.invoke('notch:set-ignore-mouse-events', { ignore, forward });
  },
  enterContextSelectionMode: () => {
    return ipcRenderer.invoke('notch:enter-context-selection');
  },
  exitContextSelectionMode: () => {
    return ipcRenderer.invoke('notch:exit-context-selection');
  },
  enterWakeOverlay: () => {
    return ipcRenderer.invoke('notch:enter-wake-overlay');
  },
  exitWakeOverlay: () => {
    return ipcRenderer.invoke('notch:exit-wake-overlay');
  },
  closeApp: () => {
    return ipcRenderer.invoke('notch:close');
  },
  minimizeApp: () => {
    return ipcRenderer.invoke('notch:minimize');
  },
  recenterWindow: () => {
    return ipcRenderer.invoke('notch:recenter');
  },
  onStateTrigger: (callback: (action: string) => void) => {
    const handler = (_event: Electron.IpcRendererEvent, action: string) => {
      callback(action);
    };
    ipcRenderer.on('notch:trigger-action', handler);
    return () => {
      ipcRenderer.removeListener('notch:trigger-action', handler);
    };
  },
  getDisplayBounds: () => {
    return ipcRenderer.invoke('notch:get-display-bounds');
  },
  openUrl: (url: string) => {
    return ipcRenderer.invoke('notch:open-url', url);
  },
  openCameraSettings: () => {
    return ipcRenderer.invoke('notch:open-camera-settings');
  },
  engine: {
    getStatus: () => ipcRenderer.invoke('engine:get-status'),
    start: () => ipcRenderer.invoke('engine:start'),
    stop: () => ipcRenderer.invoke('engine:stop'),
    restart: () => ipcRenderer.invoke('engine:restart'),
    onStatusChange: (callback: (status: any) => void) => {
      const handler = (_event: Electron.IpcRendererEvent, status: any) => {
        callback(status);
      };
      ipcRenderer.on('engine:status-change', handler);
      return () => {
        ipcRenderer.removeListener('engine:status-change', handler);
      };
    },
  },
  config: {
    get: () => ipcRenderer.invoke('config:get'),
    set: (patch: any) => ipcRenderer.invoke('config:set', patch),
    reset: () => ipcRenderer.invoke('config:reset'),
  },
};

contextBridge.exposeInMainWorld('electronAPI', electronAPI);
