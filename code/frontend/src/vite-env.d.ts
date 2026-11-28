/// <reference types="vite/client" />

export interface ElectronWatcherEvent {
  id: string;
  filename: string;
  status: 'queued' | 'uploading' | 'processed' | 'duplicate' | 'error';
  message: string;
  timestamp: string;
}

export interface ElectronWatchFolderStatus {
  watchFolder: string;
  apiBaseUrl: string;
  queuedCount: number;
  recentEvents: ElectronWatcherEvent[];
}

export interface ElectronAPI {
  isElectron: boolean;
  apiBaseUrl: string;
  getWatchFolderStatus: () => Promise<ElectronWatchFolderStatus>;
  setAuthToken: (token: string | null) => Promise<{ ok: boolean; queuedCount: number }>;
  openWatchFolder: () => Promise<{ ok: boolean; watchFolder: string }>;
  onWatcherEvent: (callback: (event: ElectronWatcherEvent) => void) => () => void;
}

declare global {
  interface Window {
    electronAPI?: ElectronAPI;
  }
}
