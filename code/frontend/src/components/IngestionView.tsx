import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  FolderOpen,
  Loader2,
  Monitor,
  RefreshCw,
  ShieldCheck,
  UploadCloud,
} from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest } from '../api';
import { IngestJob, IngestLog, NavTab, RoleType } from '../types';
import type { ElectronWatcherEvent } from '../vite-env';
import { formatJobStatus } from '@/lib/utils';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';

function computeProgressPercent(job: IngestJob): number {
  if (job.status === 'completed') return 100;
  if (job.status === 'failed') return 100;
  if (job.status === 'queued') return 10;
  if (job.status === 'parsing') {
    const base = job.files_total > 0 ? (job.files_parsed / job.files_total) * 40 : 20;
    return Math.min(55, Math.round(15 + base));
  }
  if (job.status === 'ai_processing') {
    if (job.ai_total <= 0) return 90;
    return Math.min(99, Math.round(55 + (job.ai_completed / job.ai_total) * 44));
  }
  return 0;
}

interface IngestionViewProps {
  onNavigate?: (tab: NavTab) => void;
  userRole?: RoleType;
}

export const IngestionView: React.FC<IngestionViewProps> = ({ onNavigate, userRole }) => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);
  const [batchLoading, setBatchLoading] = useState(false);
  const [activeJob, setActiveJob] = useState<IngestJob | null>(null);
  const [batchMessage, setBatchMessage] = useState<string | null>(null);
  const [logs, setLogs] = useState<IngestLog[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [watchFolder, setWatchFolder] = useState<string | null>(null);
  const [watcherEvents, setWatcherEvents] = useState<ElectronWatcherEvent[]>([]);

  const loadLogs = async () => {
    try {
      const data = await apiRequest<IngestLog[]>('/ingest/logs');
      setLogs(data);
    } catch {
      // ignore initial empty error
    }
  };

  useEffect(() => {
    void loadLogs();
    if (!window.electronAPI) return;

    void window.electronAPI.getWatchFolderStatus().then((st) => {
      setWatchFolder(st.watchFolder);
      setWatcherEvents(st.recentEvents);
    });
    const unsubscribe = window.electronAPI.onWatcherEvent((ev) => {
      setWatcherEvents((prev) => [ev, ...prev].slice(0, 20));
      if (ev.status === 'processed') {
        void loadLogs();
      }
    });
    return unsubscribe;
  }, []);

  useEffect(() => {
    if (!activeJob) return;
    if (activeJob.status === 'completed' || activeJob.status === 'failed') return;

    const interval = setInterval(async () => {
      try {
        const updated = await apiRequest<IngestJob>(`/ingest/status/${activeJob.job_id}`);
        setActiveJob(updated);
        if (updated.status === 'completed' || updated.status === 'failed') {
          await loadLogs();
          if (updated.status === 'completed') {
            toast.success(`Обработка «${updated.filename}» завершена`);
          } else {
            toast.error(updated.error_message || 'Ошибка обработки файла');
          }
        }
      } catch {
        // ignore transient poll errors
      }
    }, 700);

    return () => clearInterval(interval);
  }, [activeJob?.job_id, activeJob?.status]);

  const uploadFiles = async (fileList: FileList | File[]) => {
    const files = Array.from(fileList);
    if (files.length === 0) return;

    setError(null);
    setUploading(true);
    try {
      for (const file of files) {
        const formData = new FormData();
        formData.append('file', file);
        const job = await apiRequest<IngestJob>('/ingest', {
          method: 'POST',
          body: formData,
        });
        setActiveJob(job);
        toast.info(`Файл «${file.name}» отправлен в фоновую обработку`);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Ошибка загрузки файла';
      setError(msg);
      toast.error(msg);
    } finally {
      setUploading(false);
    }
  };

  const handleDemoUpload = async () => {
    setError(null);
    setDemoLoading(true);
    try {
      const job = await apiRequest<IngestJob>('/ingest/demo', { method: 'POST' });
      setActiveJob(job);
      toast.info('Демо-пакет из 6 визитов запущен в обработку');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Ошибка запуска демо-пакета';
      setError(msg);
      toast.error(msg);
    } finally {
      setDemoLoading(false);
    }
  };

  const handleBatchRecalc = async () => {
    setError(null);
    setBatchMessage(null);
    setBatchLoading(true);
    try {
      const res = await apiRequest<{ message: string }>('/ingest/batch-recalculate', {
        method: 'POST',
      });
      setBatchMessage(res.message);
      toast.success('DWH-витрины RFM и LTV пересчитаны');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Ошибка пересчёта DWH-витрин';
      setError(msg);
      toast.error(msg);
    } finally {
      setBatchLoading(false);
    }
  };

  const progress = activeJob ? computeProgressPercent(activeJob) : 0;
  const isJobRunning =
    activeJob !== null && activeJob.status !== 'completed' && activeJob.status !== 'failed';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="page-title text-[var(--text-primary)]">
            Загрузка выгрузок МИС (Ingestion)
          </h2>
          <p className="text-[15px] text-[var(--text-secondary)] mt-2">
            Поддержка .xls, .xlsx, .zip и .rar до 150 МБ. Обработка через ClickHouse и PII Guard
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            type="button"
            onClick={() => void handleDemoUpload()}
            disabled={demoLoading}
            className="brand-fill border-0 font-medium text-xs gap-2 h-9"
          >
            <FileSpreadsheet size={16} strokeWidth={1.75} />
            <span>{demoLoading ? 'Загрузка…' : 'Загрузить демо-пакет'}</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => void handleBatchRecalc()}
            disabled={batchLoading}
            className="bg-[var(--bg-surface)] hover:bg-[var(--bg-elevated)] border-[var(--border-subtle)] hover:border-[var(--border-hover)] text-[var(--text-primary)] text-xs gap-2 h-9"
          >
            <RefreshCw
              size={16}
              strokeWidth={1.75}
              className={`text-[var(--icon-accent)] ${batchLoading ? 'animate-spin' : ''}`}
            />
            <span>Пересчитать DWH (RFM и LTV)</span>
          </Button>
        </div>
      </div>

      {window.electronAPI && watchFolder && (
        <div className="bg-[var(--bg-surface)] border border-brand/30 rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="w-8 h-8 shrink-0 rounded-lg bg-brand/10 border border-brand/30 flex items-center justify-center text-[var(--icon-accent)]">
                <Monitor size={16} strokeWidth={1.75} />
              </div>
              <div>
                <div className="text-sm font-medium text-[var(--text-primary)]">
                  Electron File Watcher (chokidar) активен
                </div>
                <div className="text-xs text-[var(--text-secondary)] font-mono break-all">{watchFolder}</div>
              </div>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void window.electronAPI?.openWatchFolder()}
              className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] text-xs gap-1.5"
            >
              <FolderOpen size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
              <span>Открыть ./watch_folder</span>
            </Button>
          </div>
          {watcherEvents.length > 0 && (
            <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3 space-y-1.5 max-h-36 overflow-y-auto">
              {watcherEvents.map((ev) => (
                <div key={ev.id} className="flex items-center justify-between gap-3 text-xs">
                  <span className="font-mono text-[var(--text-primary)] truncate">{ev.filename}</span>
                  <span
                    className={
                      ev.status === 'error'
                        ? 'text-danger'
                        : ev.status === 'processed'
                        ? 'text-[var(--icon-accent)]'
                        : 'text-[var(--text-secondary)]'
                    }
                  >
                    {ev.message}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2.5 p-3.5 rounded-lg bg-danger/10 border border-danger/30 text-sm text-danger">
          <AlertTriangle size={16} strokeWidth={1.75} className="shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {batchMessage && (
        <div className="flex items-center gap-2.5 p-3.5 rounded-lg bg-brand/10 border border-brand/30 text-sm text-[var(--icon-accent)]">
          <Database size={16} strokeWidth={1.75} className="shrink-0" />
          <span>{batchMessage}</span>
        </div>
      )}

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (e.dataTransfer.files?.length) {
            void uploadFiles(e.dataTransfer.files);
          }
        }}
        onClick={() => fileInputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            fileInputRef.current?.click();
          }
        }}
        role="button"
        tabIndex={0}
        aria-label="Выбрать файлы выгрузки для загрузки"
        className={`negative cursor-pointer rounded-2xl border-2 border-dashed px-10 py-14 text-center transition-[border-color,box-shadow] ${
          dragging ? '!border-[rgb(var(--c-brand))] shadow-[0_0_0_6px_rgb(var(--c-brand)/0.18)]' : 'hover:!border-[var(--border-hover)]'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".xls,.xlsx,.zip,.rar,.7z"
          multiple
          className="hidden"
          onChange={(e) => {
            if (e.target.files?.length) {
              void uploadFiles(e.target.files);
            }
            e.target.value = '';
          }}
        />
        <div className="w-14 h-14 rounded-full border border-[var(--border-hover)] flex items-center justify-center mx-auto mb-5 text-[var(--icon-accent)]">
          <UploadCloud size={24} strokeWidth={1.5} aria-hidden="true" />
        </div>
        <div className="font-display text-lg font-medium tracking-tight text-[var(--text-primary)]">
          {uploading
            ? 'Отправка файлов на сервер…'
            : 'Перетащите .xls, .xlsx, .zip или .rar архив сюда (до 150 MB)'}
        </div>
        <div className="text-xs text-[var(--text-secondary)] mt-1">
          Фоновая 2-фазная обработка: быстрая bulk-загрузка в БД + AI-анализ комментариев
        </div>
      </div>

      {activeJob && (
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-2.5">
              {isJobRunning ? (
                <Loader2 size={18} strokeWidth={1.75} className="text-[var(--icon-accent)] animate-spin" />
              ) : activeJob.status === 'failed' ? (
                <AlertTriangle size={18} strokeWidth={1.75} className="text-danger" />
              ) : (
                <CheckCircle2 size={18} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
              )}
              <div>
                <div className="text-sm font-medium text-[var(--text-primary)] break-all">{activeJob.filename}</div>
                <div className="text-xs text-[var(--text-secondary)] font-mono">
                  Статус: {formatJobStatus(activeJob.status)}
                </div>
              </div>
            </div>
            <div className="text-sm font-semibold text-[var(--icon-accent)] tabular-nums">{progress}%</div>
          </div>

          <Progress
            value={progress}
            className="h-2 bg-[var(--bg-app)] border border-[var(--border-subtle)]"
          />

          <div className="ledger ledger-sm grid grid-cols-2 sm:grid-cols-5 text-xs">
            <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3">
              <div className="text-[var(--text-secondary)]">Распаковано</div>
              <div className="text-[var(--text-primary)] font-semibold mt-0.5 tabular-nums">
                {activeJob.files_unpacked} / {activeJob.files_total || activeJob.files_unpacked}
              </div>
            </div>
            <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3">
              <div className="text-[var(--text-secondary)]">Распарсено</div>
              <div className="text-[var(--text-primary)] font-semibold mt-0.5 tabular-nums">
                {activeJob.files_parsed} (дубл: {activeJob.files_duplicate})
              </div>
            </div>
            <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3">
              <div className="text-[var(--text-secondary)]">Визитов в БД</div>
              <div className="text-[var(--text-primary)] font-semibold mt-0.5 tabular-nums">
                {activeJob.visits_saved}
              </div>
            </div>
            <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3">
              <div className="text-[var(--text-secondary)]">AI-анализ</div>
              <div className="text-[var(--icon-accent)] font-semibold mt-0.5 tabular-nums">
                {activeJob.ai_completed} / {activeJob.ai_total}
              </div>
            </div>
            <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3">
              <div className="text-[var(--text-secondary)]">Офферы / DND</div>
              <div className="text-[var(--text-primary)] font-semibold mt-0.5 tabular-nums">
                {activeJob.created_offers} / <span className="text-danger">{activeJob.dnd_blocked}</span>
              </div>
            </div>
          </div>

          {activeJob.status === 'completed' && onNavigate && (
            <div className="flex flex-wrap items-center justify-between gap-3 bg-brand/10 border border-brand/30 rounded-lg px-4 py-3">
              <div className="text-xs text-[var(--icon-accent)]">
                Загрузка завершена! Данные готовы в DWH, профилях 360° и очереди AI-офферов.
              </div>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  onClick={() => onNavigate('patients')}
                  className="brand-fill border-0 font-medium text-xs h-8"
                >
                  Открыть базу 360°
                </Button>
                {userRole === 'director' && (
                  <>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => onNavigate('offers')}
                      className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] text-xs h-8"
                    >
                      AI-офферы
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => onNavigate('analytics')}
                      className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] text-xs h-8"
                    >
                      Аналитика
                    </Button>
                  </>
                )}
              </div>
            </div>
          )}

          {activeJob.error_message && (
            <div className="text-xs text-danger bg-danger/10 border border-danger/30 rounded-lg p-3">
              {activeJob.error_message}
            </div>
          )}

          <div className="space-y-2">
            <div className="text-xs font-medium text-[var(--text-secondary)] flex items-center gap-1.5">
              <ShieldCheck size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
              <span>Живой лог фоновой обработки</span>
            </div>
            <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3.5 space-y-1.5 font-mono text-xs max-h-60 overflow-y-auto">
              {activeJob.steps.map((step, i) => (
                <div key={i} className="text-[var(--text-secondary)]">
                  {step}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileSpreadsheet size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
            <h3 className="text-sm font-medium text-[var(--text-primary)]">История загрузок</h3>
          </div>
          <span className="text-xs text-[var(--text-secondary)] tabular-nums">{logs.length} записей</span>
        </div>

        <div className="max-h-[320px] overflow-y-auto">
        <Table>
          <TableHeader className="sticky top-0 bg-[var(--bg-surface)] z-10">
            <TableRow className="border-[var(--border-subtle)] bg-[var(--bg-app)]/50 hover:bg-[var(--bg-app)]/50">
              <TableHead className="text-[11px] text-[var(--text-secondary)]">Файл</TableHead>
              <TableHead className="text-[11px] text-[var(--text-secondary)]">SHA-256 / Автор</TableHead>
              <TableHead className="text-[11px] text-[var(--text-secondary)] text-right">Строк</TableHead>
              <TableHead className="text-[11px] text-[var(--text-secondary)] text-right">Статус</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {logs.length === 0 ? (
              <TableRow className="border-[var(--border-subtle)] hover:bg-transparent">
                <TableCell colSpan={4} className="py-8 text-center text-sm text-[var(--text-secondary)]">
                  Загрузите .xls, .xlsx, .zip или .rar архив, чтобы запустить пайплайн обработки.
                </TableCell>
              </TableRow>
            ) : (
              logs.map((log) => (
                <TableRow key={log.ingest_id} className="border-[var(--border-subtle)] hover:bg-[var(--bg-elevated)]/60">
                  <TableCell className="font-medium text-[var(--text-primary)]">{log.filename}</TableCell>
                  <TableCell className="text-xs text-[var(--text-secondary)] tabular-nums">
                    <span translate="no">{log.sha256.slice(0, 12)}…</span>
                    {log.uploaded_by_email ? <span className="block font-sans">{log.uploaded_by_email}</span> : null}
                  </TableCell>
                  <TableCell className="text-right text-xs text-[var(--text-primary)] tabular-nums">
                    {log.rows_processed.toLocaleString('ru-RU')}
                  </TableCell>
                  <TableCell className="text-right">
                    <Badge
                      variant="outline"
                      className={`text-[11px] ${
                        log.status.toLowerCase() === 'processed'
                          ? 'bg-ok/10 text-ok border-ok/25'
                          : 'bg-[var(--bg-app)] text-[var(--text-secondary)] border-[var(--border-subtle)]'
                      }`}
                    >
                      {formatJobStatus(log.status.toLowerCase())}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
        </div>
      </div>
    </div>
  );
};
