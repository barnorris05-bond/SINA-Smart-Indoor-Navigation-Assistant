import { app, BrowserWindow, screen, ipcMain, globalShortcut, shell } from 'electron';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

import fs from 'fs';
import { ConfigManager } from './configManager';
import { EngineSupervisor } from './engineSupervisor';

// Set application identity explicitly
app.name = 'SINA Notch';

// Configure a stable, dedicated, writable userData directory under local app data
const localAppData = process.env.LOCALAPPDATA || path.join(process.env.USERPROFILE || '', 'AppData', 'Local');
const stableUserDataPath = path.join(localAppData, 'SINA-Notch');

if (!fs.existsSync(stableUserDataPath)) {
  fs.mkdirSync(stableUserDataPath, { recursive: true });
}
app.setPath('userData', stableUserDataPath);

// Prevent multiple concurrent Electron instances from colliding and locking the disk/GPU caches
const gotTheLock = app.requestSingleInstanceLock();
if (!gotTheLock) {
  app.exit(0);
}

const configManager = new ConfigManager();
const engineSupervisor = new EngineSupervisor();

let mainWindow: BrowserWindow | null = null;
let isContextSelecting = false;

// Standard compact pill dimensions in logical pixels
const NOTCH_WIDTH = 224;
const NOTCH_HEIGHT = 50;
const TOP_MARGIN = 14;

function calculateNotchBounds(width: number, height: number) {
  const primaryDisplay = screen.getPrimaryDisplay();
  const { workArea } = primaryDisplay;
  const x = Math.round(workArea.x + (workArea.width - width) / 2);
  const y = Math.round(workArea.y + TOP_MARGIN);
  return { x, y, width, height };
}

function createMainWindow() {
  const initialBounds = calculateNotchBounds(NOTCH_WIDTH, NOTCH_HEIGHT);

  mainWindow = new BrowserWindow({
    x: initialBounds.x,
    y: initialBounds.y,
    width: initialBounds.width,
    height: initialBounds.height,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: false,
    resizable: false,
    hasShadow: false,
    backgroundColor: '#00000000',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  // Keep window always above regular apps and floating docks
  mainWindow.setAlwaysOnTop(true, 'screen-saver');
  mainWindow.setVisibleOnAllWorkspaces?.(true, { visibleOnFullScreen: true });

  const isDev = process.env.NODE_ENV === 'development' || !app.isPackaged;

  if (isDev && process.env.VITE_DEV_SERVER_URL) {
    mainWindow.loadURL(process.env.VITE_DEV_SERVER_URL);
  } else {
    // Look for built dist/index.html
    const indexPath = path.join(__dirname, '../dist/index.html');
    mainWindow.loadFile(indexPath).catch(() => {
      // Fallback if running directly from project root
      mainWindow?.loadFile(path.join(process.cwd(), 'dist/index.html'));
    });
  }

  // Handle display changes
  screen.on('display-metrics-changed', () => {
    if (mainWindow && !isContextSelecting) {
      const bounds = mainWindow.getBounds();
      const newPos = calculateNotchBounds(bounds.width, bounds.height);
      mainWindow.setBounds(newPos);
    }
  });

  // Diagnostics: a failed preload silently degrades the HUD into web mode
  // (no engine status, no bridge token), so surface it in the log.
  mainWindow.webContents.on('preload-error', (_event, preloadPath, error) => {
    console.error('[Preload] failed:', preloadPath, error);
  });
  mainWindow.webContents.on('did-finish-load', async () => {
    try {
      const api = await mainWindow?.webContents.executeJavaScript('typeof window.electronAPI');
      console.log(`[Renderer] electronAPI = ${api}`);
    } catch (err) {
      console.warn('[Renderer] electronAPI probe failed:', err);
    }
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

// IPC Handlers
ipcMain.handle('notch:resize', (_event, { width, height, animated = true }) => {
  if (!mainWindow || isContextSelecting) return;

  const current = mainWindow.getBounds();
  const centerX = current.x + current.width / 2;
  const newX = Math.round(centerX - width / 2);
  mainWindow.setBounds({ x: newX, y: current.y, width, height }, animated);
});

ipcMain.handle('notch:recenter', () => {
  if (!mainWindow) return;
  const bounds = mainWindow.getBounds();
  const newPos = calculateNotchBounds(bounds.width, bounds.height);
  mainWindow.setBounds(newPos, true);
});

ipcMain.handle('notch:minimize', () => {
  if (!mainWindow) return;
  mainWindow.minimize();
});

ipcMain.handle('notch:set-ignore-mouse-events', (_event, { ignore, forward = false }) => {
  if (!mainWindow) return;
  mainWindow.setIgnoreMouseEvents(ignore, { forward });
});

ipcMain.handle('notch:enter-context-selection', () => {
  if (!mainWindow) return;
  isContextSelecting = true;
  const primaryDisplay = screen.getPrimaryDisplay();
  mainWindow.setBounds(primaryDisplay.bounds, false);
});

ipcMain.handle('notch:exit-context-selection', () => {
  if (!mainWindow) return;
  isContextSelecting = false;
  const normalBounds = calculateNotchBounds(NOTCH_WIDTH, NOTCH_HEIGHT);
  mainWindow.setBounds(normalBounds, true);
});

ipcMain.handle('notch:enter-wake-overlay', () => {
  if (!mainWindow) return;
  isContextSelecting = true;
  const primaryDisplay = screen.getPrimaryDisplay();
  mainWindow.setBounds(primaryDisplay.bounds, false);
  // Allow mouse events to pass through so the user can interact with their desktop during wake
  mainWindow.setIgnoreMouseEvents(true, { forward: true });
});

ipcMain.handle('notch:exit-wake-overlay', () => {
  if (!mainWindow) return;
  mainWindow.setIgnoreMouseEvents(false);
  isContextSelecting = false;
  const normalBounds = calculateNotchBounds(NOTCH_WIDTH, NOTCH_HEIGHT);
  mainWindow.setBounds(normalBounds, true);
});

ipcMain.handle('notch:close', () => {
  app.quit();
});

ipcMain.handle('notch:get-display-bounds', () => {
  const primaryDisplay = screen.getPrimaryDisplay();
  return primaryDisplay.bounds;
});

ipcMain.handle('notch:open-url', async (_event, url: string) => {
  // Validate URL to prevent security issues
  try {
    const parsedUrl = new URL(url);
    // Only allow http and https protocols
    if (parsedUrl.protocol === 'http:' || parsedUrl.protocol === 'https:') {
      await shell.openExternal(url);
      return { success: true, url };
    } else {
      return { success: false, error: 'Invalid protocol. Only HTTP and HTTPS are allowed.' };
    }
  } catch (err) {
    return { success: false, error: err instanceof Error ? err.message : 'Invalid URL' };
  }
});

// Engine Supervisor IPC Handlers
ipcMain.handle('engine:get-status', () => {
  return engineSupervisor.getStatus();
});

ipcMain.handle('engine:start', async () => {
  return engineSupervisor.start(configManager.getConfig());
});

ipcMain.handle('engine:stop', async () => {
  return engineSupervisor.stop();
});

ipcMain.handle('engine:restart', async () => {
  return engineSupervisor.restart(configManager.getConfig());
});

// Desktop Configuration IPC Handlers
ipcMain.handle('config:get', () => {
  return configManager.getConfig();
});

ipcMain.handle('config:set', (_event, patch) => {
  const updated = configManager.setConfig(patch);
  return updated;
});

ipcMain.handle('config:reset', () => {
  return configManager.resetConfig();
});

// App Lifecycle
app.on('second-instance', () => {
  if (mainWindow) {
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  }
});

app.whenReady().then(() => {
  createMainWindow();

  // Forward engine status changes to renderer window
  engineSupervisor.onStatusChange((status) => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send('engine:status-change', status);
    }
  });

  // Auto-start Python engine if configured
  if (configManager.getConfig().autoStartEngine) {
    engineSupervisor.start(configManager.getConfig()).catch((err) => {
      console.warn('[EngineSupervisor] Auto-start engine failed:', err);
    });
  }

  // Global hotkeys to control HUD overlay
  try {
    globalShortcut.register('CommandOrControl+Shift+Space', () => {
      if (mainWindow) {
        mainWindow.webContents.send('notch:trigger-action', 'toggle-wake');
      }
    });

    globalShortcut.register('CommandOrControl+Shift+H', () => {
      if (mainWindow) {
        if (mainWindow.isVisible()) {
          mainWindow.hide();
        } else {
          mainWindow.show();
          mainWindow.focus();
        }
      }
    });

    globalShortcut.register('CommandOrControl+Shift+X', () => {
      if (mainWindow) {
        mainWindow.webContents.send('notch:trigger-action', 'toggle-click-through');
      }
    });
  } catch (err) {
    console.warn('Failed to register global shortcut:', err);
  }

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('will-quit', () => {
  globalShortcut.unregisterAll();
  engineSupervisor.stop().catch(() => {});
});
