import { contextBridge, ipcRenderer } from 'electron';

export interface WatcherEvent {
  id: string;
  filename: string;
  status: 'queued' | 'uploading' | 'processed' | 'duplicate' | 'error';
  message: string;
  timestamp: string;
}

export interface WatchFolderStatus {
  watchFolder: string;
  apiBaseUrl: string;
  queuedCount: number;
  recentEvents: WatcherEvent[];
}

const apiBaseUrl = process.env.ILFA_API_URL || 'http://localhost:18000';

contextBridge.exposeInMainWorld('electronAPI', {
  isElectron: true,
  apiBaseUrl,
  getWatchFolderStatus: (): Promise<WatchFolderStatus> =>
    ipcRenderer.invoke('watcher:get-status'),
  setAuthToken: (token: string | null): Promise<{ ok: boolean; queuedCount: number }> =>
    ipcRenderer.invoke('watcher:set-token', token),
  openWatchFolder: (): Promise<{ ok: boolean; watchFolder: string }> =>
    ipcRenderer.invoke('watcher:open-folder'),
  onWatcherEvent: (callback: (event: WatcherEvent) => void): (() => void) => {
    const listener = (_ipcEvent: Electron.IpcRendererEvent, payload: WatcherEvent) => {
      callback(payload);
    };
    ipcRenderer.on('watcher:event', listener);
    return () => ipcRenderer.removeListener('watcher:event', listener);
  },
});
