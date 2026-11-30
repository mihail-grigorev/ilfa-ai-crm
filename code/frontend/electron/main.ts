import fs from 'node:fs';
import path from 'node:path';
import chokidar, { FSWatcher } from 'chokidar';
import { app, BrowserWindow, ipcMain, shell } from 'electron';

const API_BASE_URL = process.env.ILFA_API_URL || 'http://localhost:18000';
const DEV_SERVER_URL = process.env.VITE_DEV_SERVER_URL;

// Resolve ./watch_folder from project root (parent of frontend/ or current working dir)
function resolveWatchFolder(): string {
  const cwd = process.cwd();
  const candidate = path.basename(cwd).toLowerCase() === 'frontend'
    ? path.resolve(cwd, '..', 'watch_folder')
    : path.resolve(cwd, 'watch_folder');
  fs.mkdirSync(candidate, { recursive: true });
  return candidate;
}

export interface WatcherEvent {
  id: string;
  filename: string;
  status: 'queued' | 'uploading' | 'processed' | 'duplicate' | 'error';
  message: string;
  timestamp: string;
}

const watchFolder = resolveWatchFolder();
let mainWindow: BrowserWindow | null = null;
let watcher: FSWatcher | null = null;
let authToken: string | null = null;
const pendingQueue: string[] = [];
const recentEvents: WatcherEvent[] = [];

function pushEvent(ev: WatcherEvent) {
  recentEvents.unshift(ev);
  if (recentEvents.length > 30) {
    recentEvents.pop();
  }
  mainWindow?.webContents.send('watcher:event', ev);
}

async function uploadWatchedFile(filePath: string) {
  const filename = path.basename(filePath);
  if (!authToken) {
    if (!pendingQueue.includes(filePath)) {
      pendingQueue.push(filePath);
    }
    pushEvent({
      id: `${Date.now()}-${filename}`,
      filename,
      status: 'queued',
      message: 'Ожидает входа администратора/руководителя в приложении',
      timestamp: new Date().toISOString(),
    });
    return;
  }

  pushEvent({
    id: `${Date.now()}-${filename}`,
    filename,
    status: 'uploading',
    message: `Отправка в POST ${API_BASE_URL}/api/v1/ingest...`,
    timestamp: new Date().toISOString(),
  });

  try {
    const buffer = fs.readFileSync(filePath);
    const form = new FormData();
    const blob = new Blob([buffer], { type: 'application/octet-stream' });
    form.append('file', blob, filename);

    const resp = await fetch(`${API_BASE_URL}/api/v1/ingest`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${authToken}`,
      },
      body: form,
    });

    const data = (await resp.json()) as {
      detail?: string;
      job_id?: string;
      status?: string;
      duplicate?: boolean;
      rows_processed?: number;
      created_offers?: number;
      dnd_blocked?: number;
    };

    if (!resp.ok) {
      throw new Error(data.detail || `HTTP ${resp.status}`);
    }

    if (resp.status === 202 && data.job_id) {
      pushEvent({
        id: `${Date.now()}-${filename}`,
        filename,
        status: 'uploading',
        message: `Принято в очередь (job ${data.job_id.slice(0, 8)}...)`,
        timestamp: new Date().toISOString(),
      });

      // Poll job status briefly to report completion in the Watcher UI
      for (let i = 0; i < 60; i++) {
        await new Promise((r) => setTimeout(r, 800));
        const stResp = await fetch(`${API_BASE_URL}/api/v1/ingest/status/${data.job_id}`, {
          headers: { Authorization: `Bearer ${authToken}` },
        });
        if (!stResp.ok) break;
        const job = (await stResp.json()) as {
          status: string;
          files_parsed: number;
          files_duplicate: number;
          visits_saved: number;
          created_offers: number;
          dnd_blocked: number;
          error_message?: string;
        };
        if (job.status === 'completed' || job.status === 'failed') {
          pushEvent({
            id: `${Date.now()}-${filename}`,
            filename,
            status: job.status === 'failed' ? 'error' : job.files_parsed === 0 && job.files_duplicate > 0 ? 'duplicate' : 'processed',
            message:
              job.status === 'failed'
                ? job.error_message || 'Ошибка обработки'
                : job.files_parsed === 0 && job.files_duplicate > 0
                ? 'Дубликат по SHA-256 (пропущен)'
                : `Визитов: ${job.visits_saved}, офферов: ${job.created_offers}, DND: ${job.dnd_blocked}`,
            timestamp: new Date().toISOString(),
          });
          break;
        }
      }
      return;
    }

    pushEvent({
      id: `${Date.now()}-${filename}`,
      filename,
      status: data.duplicate ? 'duplicate' : 'processed',
      message: data.duplicate
        ? 'Дубликат по SHA-256 (пропущен)'
        : `Обработано строк: ${data.rows_processed ?? 0}, офферов: ${data.created_offers ?? 0}, DND: ${data.dnd_blocked ?? 0}`,
      timestamp: new Date().toISOString(),
    });
  } catch (err) {
    pushEvent({
      id: `${Date.now()}-${filename}`,
      filename,
      status: 'error',
      message: err instanceof Error ? err.message : 'Ошибка отправки файла',
      timestamp: new Date().toISOString(),
    });
  }
}

async function flushQueue() {
  if (!authToken || pendingQueue.length === 0) return;
  const copy = [...pendingQueue];
  pendingQueue.length = 0;
  for (const fp of copy) {
    if (fs.existsSync(fp)) {
      await uploadWatchedFile(fp);
    }
  }
}

function startFileWatcher() {
  watcher = chokidar.watch(watchFolder, {
    ignoreInitial: true,
    depth: 2,
    awaitWriteFinish: {
      stabilityThreshold: 800,
      pollInterval: 150,
    },
  });

  watcher.on('add', (filePath: string) => {
    const lower = filePath.toLowerCase();
    if (lower.endsWith('.xls') || lower.endsWith('.xlsx') || lower.endsWith('.zip') || lower.endsWith('.rar') || lower.endsWith('.7z')) {
      void uploadWatchedFile(filePath);
    }
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1100,
    minHeight: 720,
    backgroundColor: '#0F1115',
    title: 'Ильфа AI-CRM Desktop',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  if (DEV_SERVER_URL) {
    void mainWindow.loadURL(DEV_SERVER_URL);
  } else {
    void mainWindow.loadFile(path.join(__dirname, '..', 'dist', 'index.html'));
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

ipcMain.handle('watcher:get-status', () => ({
  watchFolder,
  apiBaseUrl: API_BASE_URL,
  queuedCount: pendingQueue.length,
  recentEvents,
}));

ipcMain.handle('watcher:set-token', async (_event, token: string | null) => {
  authToken = token;
  if (token) {
    await flushQueue();
  }
  return { ok: true, queuedCount: pendingQueue.length };
});

ipcMain.handle('watcher:open-folder', async () => {
  await shell.openPath(watchFolder);
  return { ok: true, watchFolder };
});

app.whenReady().then(() => {
  startFileWatcher();
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('window-all-closed', () => {
  void watcher?.close();
  if (process.platform !== 'darwin') {
    app.quit();
  }
});
