import { app, BrowserWindow, screen, ipcMain, globalShortcut, shell } from 'electron';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

import fs from 'fs';
import { ConfigManager, sanitizeConfigPatch } from './configManager';
import { EngineSupervisor } from './engineSupervisor';
import { clampToDisplays, unionBounds, centerTopPosition, clampSize } from './windowGeometry';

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
let clickThroughActive = false;
let persistTimer: NodeJS.Timeout | null = null;

// The collapsed pill is the user's anchor. Expanding grows downward from it
// and collapsing returns to it, so a hazard panel never permanently drags the
// HUD upward (the panel is taller than the work area margin allows).
let anchorCenterX = 0;
let anchorTop = 0;
// Bounds to return to after a fullscreen overlay (wake / context selection).
let boundsBeforeOverlay: Electron.Rectangle | null = null;

function setAnchor(bounds: { x: number; y: number; width: number }) {
  anchorCenterX = bounds.x + bounds.width / 2;
  anchorTop = bounds.y;
}

// Standard compact pill dimensions in logical (DIP) pixels
// Must match the collapsed pill the renderer requests (App.tsx), otherwise the
// first resize shifts a restored position by half the width difference.
const NOTCH_WIDTH = 240;
const NOTCH_HEIGHT = 52;
const TOP_MARGIN = 14;
const MIN_W = 120;
const MIN_H = 40;
const MAX_W = 1200;
const MAX_H = 900;

function displayWorkAreas() {
  return screen.getAllDisplays().map((d) => d.workArea);
}

/** Saved position (clamped to a currently attached display) or centered top. */
function resolveRestoreBounds(width: number, height: number) {
  const saved = configManager.getConfig().savedWindowPos;
  if (saved) {
    return clampToDisplays(saved.x, saved.y, width, height, displayWorkAreas());
  }
  return centerTopPosition(width, height, screen.getPrimaryDisplay().workArea, TOP_MARGIN);
}

function persistWindowPosition() {
  if (!mainWindow || mainWindow.isDestroyed() || isContextSelecting) return;
  const bounds = mainWindow.getBounds();
  // Only the collapsed pill is a meaningful location; expanded panels are
  // transient and are clamped to the work area, which would drift the anchor.
  if (bounds.width > 300) return;
  configManager.setConfig({ savedWindowPos: { x: bounds.x, y: bounds.y } });
}

function schedulePersistPosition() {
  if (isContextSelecting) return;
  if (persistTimer) clearTimeout(persistTimer);
  persistTimer = setTimeout(() => {
    persistTimer = null;
    persistWindowPosition();
  }, 400);
}

/** Single place that owns native click-through state, so it cannot drift. */
function applyClickThrough(ignore: boolean) {
  clickThroughActive = ignore;
  if (mainWindow && !mainWindow.isDestroyed()) {
    // forward:true keeps pointer moves flowing to the renderer so hover
    // affordances still work while clicks pass through to the desktop.
    mainWindow.setIgnoreMouseEvents(ignore, { forward: true });
  }
}

function createMainWindow() {
  const initialBounds = resolveRestoreBounds(NOTCH_WIDTH, NOTCH_HEIGHT);
  setAnchor(initialBounds);

  mainWindow = new BrowserWindow({
    x: initialBounds.x,
    y: initialBounds.y,
    width: initialBounds.width,
    height: initialBounds.height,
    // Start hidden so a freshly launched overlay never steals focus from the
    // app the user is working in; shown via showInactive() once painted.
    show: false,
    frame: false,
    transparent: true,
    alwaysOnTop: configManager.getConfig().alwaysOnTop,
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
  mainWindow.setAlwaysOnTop(configManager.getConfig().alwaysOnTop, 'screen-saver');
  mainWindow.setVisibleOnAllWorkspaces?.(true, { visibleOnFullScreen: true });

  // Honor the persisted idle click-through preference before the renderer even
  // loads, so an idle HUD never swallows the first click.
  applyClickThrough(configManager.getConfig().clickThroughOnIdle);

  mainWindow.once('ready-to-show', () => {
    mainWindow?.showInactive();
  });

  mainWindow.on('move', () => {
    if (!mainWindow || isContextSelecting) return;
    const bounds = mainWindow.getBounds();
    // Programmatic expand/collapse also emits 'move'; only a user-positioned
    // collapsed pill should update the saved anchor.
    if (bounds.width <= 300) {
      setAnchor(bounds);
      schedulePersistPosition();
    }
  });

  // A dead renderer leaves an invisible window that still owns the camera
  // bridge; quit so the engine stop path runs instead of leaving a zombie.
  mainWindow.webContents.on('render-process-gone', (_event, details) => {
    console.error('[Renderer] process gone:', details.reason, details.exitCode);
    app.quit();
  });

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
ipcMain.handle('notch:resize', (_event, payload: unknown) => {
  if (!mainWindow || isContextSelecting) return;
  const { width, height, animated = true } = (payload ?? {}) as Record<string, unknown>;
  const size = clampSize(Number(width), Number(height), MIN_W, MIN_H, MAX_W, MAX_H);

  // Keep the collapsed anchor fixed: expand/collapse from the same spot.
  const newX = Math.round(anchorCenterX - size.width / 2);
  const next = clampToDisplays(newX, anchorTop, size.width, size.height, displayWorkAreas());
  mainWindow.setBounds(next, animated !== false);
});

ipcMain.handle('notch:recenter', () => {
  if (!mainWindow) return;
  // Recenter is an explicit user action: forget the custom position.
  configManager.setConfig({ savedWindowPos: null });
  const bounds = mainWindow.getBounds();
  const newPos = centerTopPosition(
    bounds.width,
    bounds.height,
    screen.getPrimaryDisplay().workArea,
    TOP_MARGIN
  );
  setAnchor(newPos);
  mainWindow.setBounds(newPos, true);
});

ipcMain.handle('notch:minimize', () => {
  if (!mainWindow) return;
  mainWindow.minimize();
});

ipcMain.handle('notch:set-ignore-mouse-events', (_event, payload: unknown) => {
  if (!mainWindow) return;
  const { ignore } = (payload ?? {}) as Record<string, unknown>;
  if (typeof ignore !== 'boolean') return;
  applyClickThrough(ignore);
});

ipcMain.handle('notch:enter-context-selection', () => {
  if (!mainWindow) return;
  boundsBeforeOverlay = mainWindow.getBounds();
  isContextSelecting = true;
  // Cover every attached display, including ones left of / above the primary.
  mainWindow.setBounds(unionBounds(displayWorkAreas()), false);
});

ipcMain.handle('notch:exit-context-selection', () => {
  if (!mainWindow) return;
  isContextSelecting = false;
  const restored = boundsBeforeOverlay ?? resolveRestoreBounds(NOTCH_WIDTH, NOTCH_HEIGHT);
  boundsBeforeOverlay = null;
  setAnchor(restored);
  mainWindow.setBounds(restored, true);
});

ipcMain.handle('notch:enter-wake-overlay', () => {
  if (!mainWindow) return;
  boundsBeforeOverlay = mainWindow.getBounds();
  isContextSelecting = true;
  const display = screen.getDisplayMatching(mainWindow.getBounds());
  mainWindow.setBounds(display.bounds, false);
  // Allow mouse events to pass through so the user can interact with their desktop during wake
  applyClickThrough(true);
});

ipcMain.handle('notch:exit-wake-overlay', () => {
  if (!mainWindow) return;
  isContextSelecting = false;
  // Restore the pill exactly as it was: using the fullscreen bounds here would
  // clamp the anchor to the screen origin and lose the user's position.
  const restored = boundsBeforeOverlay ?? resolveRestoreBounds(NOTCH_WIDTH, NOTCH_HEIGHT);
  boundsBeforeOverlay = null;
  setAnchor(restored);
  mainWindow.setBounds(restored, true);
  applyClickThrough(configManager.getConfig().clickThroughOnIdle);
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

ipcMain.handle('config:set', (_event, patch: unknown) => {
  const sanitized = sanitizeConfigPatch(patch);
  const updated = configManager.setConfig(sanitized);
  if (typeof sanitized.alwaysOnTop === 'boolean' && mainWindow) {
    mainWindow.setAlwaysOnTop(sanitized.alwaysOnTop, 'screen-saver');
  }
  if (typeof sanitized.clickThroughOnIdle === 'boolean') {
    applyClickThrough(sanitized.clickThroughOnIdle && !isContextSelecting);
  }
  return updated;
});

ipcMain.handle('config:reset', () => {
  const reset = configManager.resetConfig();
  applyClickThrough(reset.clickThroughOnIdle);
  return reset;
});

// App Lifecycle
app.on('second-instance', () => {
  if (mainWindow) {
    if (mainWindow.isMinimized()) mainWindow.restore();
    if (!mainWindow.isVisible()) mainWindow.showInactive();
  }
});

/** Keep the HUD inside a real display after resolution / layout changes. */
function revalidatePlacement() {
  if (!mainWindow || mainWindow.isDestroyed() || isContextSelecting) return;
  const bounds = mainWindow.getBounds();
  const clamped = clampToDisplays(bounds.x, bounds.y, bounds.width, bounds.height, displayWorkAreas());
  if (clamped.x !== bounds.x || clamped.y !== bounds.y) {
    mainWindow.setBounds(clamped, false);
  }
}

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

  // Display topology changes: keep the overlay reachable instead of centering
  // over the user's own position every time Windows re-arranges monitors.
  screen.on('display-metrics-changed', revalidatePlacement);
  screen.on('display-added', revalidatePlacement);
  screen.on('display-removed', revalidatePlacement);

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
          mainWindow.showInactive();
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
  if (persistTimer) {
    clearTimeout(persistTimer);
    persistTimer = null;
  }
  persistWindowPosition();
  engineSupervisor.stop().catch(() => {});
});
