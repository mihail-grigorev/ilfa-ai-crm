import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  ExternalLink,
  Flame,
  History,
  ListTodo,
  MessageSquare,
  Phone,
  PhoneCall,
  Search,
  Sparkles,
  Wallet,
} from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest, downloadExcelFile } from '../api';
import { formatPatientName } from '@/lib/utils';
import { CallCenterSummary, CallTask } from '../types';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';

const STATUS_BADGE: Record<CallTask['status'], string> = {
  Новый: 'bg-[#3B82F6]/15 text-[#3B82F6] border-[#3B82F6]/30',
  'В работе': 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30',
  'Не дозвон': 'bg-[#F43F5E]/15 text-[#F43F5E] border-[#F43F5E]/30',
  'Записан в МИС': 'bg-[#10B981]/15 text-[#10B981] border-[#10B981]/30',
};

const PRIORITY_BADGE: Record<CallTask['priority'], { label: string; cls: string }> = {
  high: { label: 'Высокий', cls: 'bg-[#F43F5E]/15 text-[#F43F5E] border-[#F43F5E]/30' },
  medium: { label: 'Средний', cls: 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30' },
  normal: { label: 'Обычный', cls: 'bg-[var(--border-subtle)]/60 text-[var(--text-secondary)] border-[var(--border-subtle)]' },
};

type ViewSection = 'active' | 'history';
type ActiveStatusTab = 'ALL_ACTIVE' | 'Новый' | 'В работе' | 'Не дозвон';

const PAGE_SIZE = 25;

interface CallCenterViewProps {
  onOpenPatient?: (patientId: string) => void;
  readOnly?: boolean;
  onDataChanged?: () => void;
}

export const CallCenterView: React.FC<CallCenterViewProps> = ({
  onOpenPatient,
  readOnly = false,
  onDataChanged,
}) => {
  const [tasks, setTasks] = useState<CallTask[]>([]);
  const [summary, setSummary] = useState<CallCenterSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [section, setSection] = useState<ViewSection>('active');
  const [statusTab, setStatusTab] = useState<ActiveStatusTab>('ALL_ACTIVE');
  const [actionFilter, setActionFilter] = useState<'ALL' | 'call' | 'message'>('ALL');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);

  const [draftNotes, setDraftNotes] = useState<Record<string, string>>({});
  const [savingId, setSavingId] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const [bookingTask, setBookingTask] = useState<CallTask | null>(null);
  const [bookingAmount, setBookingAmount] = useState('');
  const [bookingNote, setBookingNote] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set('limit', '1000');
      if (section === 'history') {
        params.set('status', 'Записан в МИС');
      } else if (statusTab !== 'ALL_ACTIVE') {
        params.set('status', statusTab);
      }
      if (actionFilter !== 'ALL') params.set('action', actionFilter);
      if (search.trim()) params.set('search', search.trim());

      const [tasksRes, summaryRes] = await Promise.all([
        apiRequest<CallTask[]>(`/call-center/tasks?${params.toString()}`),
        apiRequest<CallCenterSummary>('/call-center/summary'),
      ]);

      const filtered =
        section === 'active' && statusTab === 'ALL_ACTIVE'
          ? tasksRes.filter((t) => t.status !== 'Записан в МИС')
          : tasksRes;

      setTasks(filtered);
      setSummary(summaryRes);
      setPage(1);

      if (filtered.length > 0) {
        setSelectedTaskId((prev) =>
          prev && filtered.some((t) => t.task_id === prev) ? prev : filtered[0].task_id
        );
      } else {
        setSelectedTaskId(null);
      }

      const notesMap: Record<string, string> = {};
      filtered.forEach((t) => {
        notesMap[t.task_id] = t.notes || '';
      });
      setDraftNotes(notesMap);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки заявок');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [section, statusTab, actionFilter]);

  const totalPages = Math.max(1, Math.ceil(tasks.length / PAGE_SIZE));
  const pagedTasks = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE;
    return tasks.slice(start, start + PAGE_SIZE);
  }, [tasks, page]);

  const selectedTask = useMemo(
    () => tasks.find((t) => t.task_id === selectedTaskId) || pagedTasks[0] || null,
    [tasks, pagedTasks, selectedTaskId]
  );

  const updateTask = async (
    taskId: string,
    payload: { status?: CallTask['status']; notes?: string; expected_revenue?: number },
    toastMsg: string
  ) => {
    setSavingId(taskId);
    try {
      await apiRequest<CallTask>(`/call-center/tasks/${taskId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      toast.success(toastMsg);
      await loadData();
      onDataChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления заявки');
    } finally {
      setSavingId(null);
    }
  };

  const openBookingModal = (task: CallTask) => {
    setBookingTask(task);
    setBookingAmount(String(Math.round(task.expected_revenue || 8500)));
    setBookingNote(draftNotes[task.task_id] || '');
  };

  const confirmBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bookingTask) return;
    const rev = Number(bookingAmount) || bookingTask.expected_revenue || 0;
    await updateTask(
      bookingTask.task_id,
      { status: 'Записан в МИС', notes: bookingNote, expected_revenue: rev },
      `Пациент записан в МИС (${rev.toLocaleString('ru-RU')} ₽)`
    );
    setBookingTask(null);
  };

  const handleCopy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      toast.success('Текст скопирован в буфер обмена');
      setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1800);
    } catch {
      toast.error('Не удалось скопировать текст');
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      await downloadExcelFile('/call-center/export', 'ilfa_call_list.xlsx');
      toast.success('Лист обзвона (.xlsx) скачан');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка экспорта .xlsx');
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-[var(--text-primary)] tracking-tight">
            Заявки оператора: Колл-центр
          </h2>
          <p className="text-sm text-[var(--text-secondary)] mt-0.5">
            {readOnly
              ? 'Режим просмотра: контроль очереди и статусов'
              : 'Активная очередь обзвона и отдельная история записей в МИС'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Tabs value={section} onValueChange={(v) => setSection(v as ViewSection)}>
            <TabsList className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] h-9 p-1">
              <TabsTrigger
                value="active"
                className="text-xs gap-1.5 data-[state=active]:gemini-gradient data-[state=active]:text-white data-[state=active]:font-medium"
              >
                <ListTodo size={14} strokeWidth={1.75} />
                <span>Активные ({Math.max(0, (summary?.total ?? 0) - (summary?.booked ?? 0))})</span>
              </TabsTrigger>
              <TabsTrigger
                value="history"
                className="text-xs gap-1.5 data-[state=active]:gemini-gradient data-[state=active]:text-white data-[state=active]:font-medium"
              >
                <History size={14} strokeWidth={1.75} />
                <span>История заявок ({summary?.booked ?? 0})</span>
              </TabsTrigger>
            </TabsList>
          </Tabs>

          <Button
            type="button"
            variant="outline"
            onClick={() => void handleExport()}
            disabled={exporting}
            className="bg-[var(--bg-surface)] hover:bg-[var(--bg-elevated)] border-[var(--border-subtle)] hover:border-[var(--border-hover)] text-[var(--text-primary)] text-xs gap-2 h-9"
          >
            <Download size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
            <span>{exporting ? 'Выгрузка...' : 'Лист обзвона (.xlsx)'}</span>
          </Button>
        </div>
      </div>

      {/* Booking Amount Dialog */}
      <Dialog open={Boolean(bookingTask)} onOpenChange={(open) => !open && setBookingTask(null)}>
        <DialogContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)] sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Подтверждение записи в МИС</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              {bookingTask?.patient_name || bookingTask?.patient_id}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={confirmBooking} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="booking-amount" className="text-xs text-[var(--text-secondary)]">
                Ориентировочная сумма записи (₽) для расчёта ROI
              </Label>
              <Input
                id="booking-amount"
                type="number"
                min={0}
                step={100}
                required
                value={bookingAmount}
                onChange={(e) => setBookingAmount(e.target.value)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)] tabular-nums"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="booking-note" className="text-xs text-[var(--text-secondary)]">
                Заметка оператора (дата, врач)
              </Label>
              <Input
                id="booking-note"
                type="text"
                value={bookingNote}
                onChange={(e) => setBookingNote(e.target.value)}
                placeholder="Например: Записан на 14:00 к Иванову А.А."
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/60"
              />
            </div>
            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setBookingTask(null)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
              >
                Отмена
              </Button>
              <Button
                type="submit"
                disabled={savingId === bookingTask?.task_id}
                className="gemini-gradient border-0 text-white font-medium"
              >
                Подтвердить запись
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Compact KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <button
          type="button"
          onClick={() => setActionFilter(actionFilter === 'call' ? 'ALL' : 'call')}
          className={`text-left bg-[var(--bg-surface)] border rounded-xl px-4 py-3 transition-colors ${
            actionFilter === 'call' ? 'border-[#4285F4]' : 'border-[var(--border-subtle)] hover:border-[var(--border-hover)]'
          }`}
        >
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Позвонить клиенту</span>
            <PhoneCall size={15} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
          </div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
            {summary?.to_call ?? 0}
          </div>
        </button>

        <button
          type="button"
          onClick={() => setActionFilter(actionFilter === 'message' ? 'ALL' : 'message')}
          className={`text-left bg-[var(--bg-surface)] border rounded-xl px-4 py-3 transition-colors ${
            actionFilter === 'message' ? 'border-[#3B82F6]' : 'border-[var(--border-subtle)] hover:border-[var(--border-hover)]'
          }`}
        >
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Лучше написать</span>
            <MessageSquare size={15} strokeWidth={1.75} className="text-[#3B82F6]" />
          </div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
            {summary?.to_message ?? 0}
          </div>
        </button>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl px-4 py-3">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Высокий приоритет</span>
            <Flame size={15} strokeWidth={1.75} className="text-[#F43F5E]" />
          </div>
          <div className="text-xl font-semibold text-[#F43F5E] mt-1 tabular-nums">
            {summary?.high_priority ?? 0}
          </div>
        </div>

        <button
          type="button"
          onClick={() => setSection('history')}
          className={`text-left bg-[var(--bg-surface)] border rounded-xl px-4 py-3 transition-colors ${
            section === 'history' ? 'border-[#10B981]' : 'border-[var(--border-subtle)] hover:border-[var(--border-hover)]'
          }`}
        >
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Записаны в МИС</span>
            <CheckCircle2 size={15} strokeWidth={1.75} className="text-[#10B981]" />
          </div>
          <div className="text-xl font-semibold text-[#10B981] mt-1 tabular-nums">
            {summary?.booked ?? 0}{' '}
            <span className="text-xs font-normal text-[var(--text-secondary)]">
              ({(summary?.booked_revenue ?? 0).toLocaleString('ru-RU')} ₽)
            </span>
          </div>
        </button>
      </div>

      {/* Filters Bar */}
      <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-3 flex flex-wrap items-center gap-3">
        {section === 'active' && (
          <Tabs value={statusTab} onValueChange={(v) => setStatusTab(v as ActiveStatusTab)}>
            <TabsList className="bg-[var(--bg-app)] border border-[var(--border-subtle)] h-9 p-1">
              <TabsTrigger value="ALL_ACTIVE" className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white">
                Все активные
              </TabsTrigger>
              <TabsTrigger value="Новый" className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white">
                Новые
              </TabsTrigger>
              <TabsTrigger value="В работе" className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white">
                В работе
              </TabsTrigger>
              <TabsTrigger value="Не дозвон" className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white">
                Не дозвон
              </TabsTrigger>
            </TabsList>
          </Tabs>
        )}

        <div className="relative flex-1 min-w-[200px]">
          <Search size={16} strokeWidth={1.75} className="text-[var(--text-secondary)] absolute left-3 top-1/2 -translate-y-1/2" />
          <Input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void loadData();
            }}
            placeholder="Поиск по ФИО, телефону или причине..."
            className="bg-[var(--bg-app)] border-[var(--border-subtle)] pl-9 h-9 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/60"
          />
        </div>

        <Button
          type="button"
          variant="outline"
          onClick={() => void loadData()}
          className="h-9 bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] text-xs"
        >
          Найти
        </Button>
      </div>

      {/* Main Content */}
      {loading ? (
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-12 text-center text-sm text-[var(--text-secondary)]">
          Загрузка заявок оператора...
        </div>
      ) : tasks.length === 0 ? (
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-12 text-center space-y-2">
          <AlertCircle size={22} strokeWidth={1.75} className="text-[var(--text-secondary)] mx-auto" />
          <div className="text-sm text-[var(--text-primary)] font-medium">
            {section === 'history' ? 'История записей в МИС пока пуста' : 'Активных заявок по фильтрам нет'}
          </div>
          <div className="text-xs text-[var(--text-secondary)]">
            {section === 'history'
              ? 'Когда оператор подтвердит запись пациента в МИС, она появится здесь.'
              : 'Одобрите AI-офферы во вкладке «Модерация офферов» или создайте заявку из карточки пациента 360°.'}
          </div>
        </div>
      ) : section === 'history' ? (
        /* HISTORY TABLE */
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl overflow-hidden flex flex-col">
          <div className="max-h-[calc(100vh-23rem)] overflow-y-auto">
            <Table>
              <TableHeader className="sticky top-0 bg-[var(--bg-surface)] z-10">
                <TableRow className="border-[var(--border-subtle)] hover:bg-transparent">
                  <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">Пациент</TableHead>
                  <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">Причина / Канал</TableHead>
                  <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">Заметка оператора</TableHead>
                  <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)] text-right">Сумма ROI</TableHead>
                  <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)] text-right">Действие</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {pagedTasks.map((t) => (
                  <TableRow key={t.task_id} className="border-[var(--border-subtle)] hover:bg-[var(--bg-elevated)]/60">
                    <TableCell>
                      <div className="font-medium text-[var(--text-primary)] text-sm">
                        {t.patient_name || t.patient_id}
                      </div>
                      <div className="text-xs text-[var(--text-secondary)] tabular-nums">
                        {t.patient_phone || 'Нет телефона'}
                      </div>
                    </TableCell>
                    <TableCell>
                      <div className="text-xs text-[var(--text-primary)]">{t.reason}</div>
                      <Badge variant="outline" className="mt-1 text-[10px] bg-[#10B981]/15 text-[#10B981] border-[#10B981]/30">
                        {t.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs text-[var(--text-secondary)] max-w-xs truncate">
                      {t.notes || '—'}
                    </TableCell>
                    <TableCell className="text-right font-semibold text-[#10B981] tabular-nums text-sm">
                      {t.expected_revenue.toLocaleString('ru-RU')} ₽
                    </TableCell>
                    <TableCell className="text-right">
                      {onOpenPatient && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => onOpenPatient(t.patient_id)}
                          className="h-7 text-xs bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] gap-1"
                        >
                          <ExternalLink size={12} strokeWidth={1.75} />
                          <span>360°</span>
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          {totalPages > 1 && (
            <div className="flex items-center justify-between border-t border-[var(--border-subtle)] px-4 py-2.5 text-xs text-[var(--text-secondary)] tabular-nums">
              <span>
                {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, tasks.length)} из {tasks.length}
              </span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="h-7 w-7 bg-[var(--bg-app)] border-[var(--border-subtle)]"
                >
                  <ChevronLeft size={14} strokeWidth={1.75} />
                </Button>
                <span className="text-[var(--text-primary)]">
                  {page} / {totalPages}
                </span>
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                  className="h-7 w-7 bg-[var(--bg-app)] border-[var(--border-subtle)]"
                >
                  <ChevronRight size={14} strokeWidth={1.75} />
                </Button>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* BOUNDED SPLIT-VIEW FOR ACTIVE QUEUE */
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-[calc(100vh-22.5rem)] min-h-[460px]">
          {/* Left: Paginated & Scrollable Queue */}
          <div className="lg:col-span-5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl flex flex-col overflow-hidden h-full">
            <div className="px-4 py-2.5 border-b border-[var(--border-subtle)] flex items-center justify-between text-xs text-[var(--text-secondary)] shrink-0">
              <span>Очередь заявок</span>
              <span className="tabular-nums">{tasks.length}</span>
            </div>

            <div className="flex-1 overflow-y-auto divide-y divide-[var(--border-subtle)]">
              {pagedTasks.map((t) => {
                const active = selectedTask?.task_id === t.task_id;
                const isCall = t.recommended_action === 'call';
                return (
                  <button
                    key={t.task_id}
                    type="button"
                    onClick={() => setSelectedTaskId(t.task_id)}
                    className={`w-full text-left px-4 py-3 transition-colors space-y-1.5 ${
                      active ? 'bg-[var(--bg-elevated)] border-l-2 border-l-[#4285F4]' : 'hover:bg-[var(--bg-elevated)]/50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-sm text-[var(--text-primary)] truncate">
                        {formatPatientName(t.patient_name, t.patient_id)}
                      </span>
                      <Badge
                        variant="outline"
                        className={`shrink-0 gap-1 text-[10px] ${
                          isCall
                            ? 'bg-[#4285F4]/15 text-[var(--icon-accent)] border-[#4285F4]/30'
                            : 'bg-[#3B82F6]/15 text-[#3B82F6] border-[#3B82F6]/30'
                        }`}
                      >
                        {isCall ? <PhoneCall size={11} strokeWidth={1.75} /> : <MessageSquare size={11} strokeWidth={1.75} />}
                        <span>{isCall ? 'Позвонить' : 'Написать'}</span>
                      </Badge>
                    </div>
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="text-[var(--text-secondary)] truncate">{t.reason}</span>
                      <Badge variant="outline" className={`shrink-0 text-[10px] ${STATUS_BADGE[t.status]}`}>
                        {t.status}
                      </Badge>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-[var(--text-secondary)] tabular-nums">
                      <span>{t.patient_phone || 'Нет телефона'}</span>
                      <span className="text-[var(--icon-accent)] font-medium">
                        {t.expected_revenue.toLocaleString('ru-RU')} ₽
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>

            {totalPages > 1 && (
              <div className="px-3 py-2 border-t border-[var(--border-subtle)] flex items-center justify-between text-xs text-[var(--text-secondary)] tabular-nums shrink-0 bg-[var(--bg-surface)]">
                <span>
                  {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, tasks.length)} из {tasks.length}
                </span>
                <div className="flex items-center gap-1.5">
                  <Button
                    type="button"
                    variant="outline"
                    size="icon"
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page === 1}
                    className="h-6 w-6 bg-[var(--bg-app)] border-[var(--border-subtle)]"
                  >
                    <ChevronLeft size={13} strokeWidth={1.75} />
                  </Button>
                  <span className="text-[var(--text-primary)]">
                    {page}/{totalPages}
                  </span>
                  <Button
                    type="button"
                    variant="outline"
                    size="icon"
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                    className="h-6 w-6 bg-[var(--bg-app)] border-[var(--border-subtle)]"
                  >
                    <ChevronRight size={13} strokeWidth={1.75} />
                  </Button>
                </div>
              </div>
            )}
          </div>

          {/* Right: Independently Scrollable Workspace */}
          {selectedTask && (() => {
            const isCall = selectedTask.recommended_action === 'call';
            const prioMeta = PRIORITY_BADGE[selectedTask.priority] || PRIORITY_BADGE.medium;
            const msgText = selectedTask.message_text || selectedTask.call_script;
            const mainText = isCall ? selectedTask.call_script : msgText;

            return (
              <div className="lg:col-span-7 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-5 overflow-y-auto h-full space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-4 pb-3 border-b border-[var(--border-subtle)]">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-lg font-semibold text-[var(--text-primary)]">
                        {formatPatientName(selectedTask.patient_name, selectedTask.patient_id)}
                      </h3>
                      <Badge variant="outline" className={`text-[11px] ${STATUS_BADGE[selectedTask.status]}`}>
                        {selectedTask.status}
                      </Badge>
                      <Badge variant="outline" className={`text-[11px] ${prioMeta.cls}`}>
                        {prioMeta.label}
                      </Badge>
                    </div>

                    <div className="flex flex-wrap items-center gap-2.5 text-xs">
                      <span className="inline-flex items-center gap-1.5 text-[var(--text-primary)] bg-[var(--bg-app)] border border-[var(--border-subtle)] px-2.5 py-1 rounded-lg tabular-nums">
                        <Phone size={14} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
                        {selectedTask.patient_phone || 'телефон не указан'}
                      </span>
                      {selectedTask.rfm_segment && (
                        <Badge variant="outline" className="bg-[var(--bg-app)] text-[var(--text-secondary)] border-[var(--border-subtle)]">
                          {selectedTask.rfm_segment}
                        </Badge>
                      )}
                      {onOpenPatient && (
                        <Button
                          type="button"
                          variant="link"
                          size="sm"
                          onClick={() => onOpenPatient(selectedTask.patient_id)}
                          className="h-auto p-0 text-xs text-[var(--icon-accent)] gap-1"
                        >
                          <ExternalLink size={14} strokeWidth={1.75} />
                          <span>Открыть Профиль 360°</span>
                        </Button>
                      )}
                    </div>
                  </div>

                  <div className="text-right space-y-1 tabular-nums">
                    <div className="text-xs text-[var(--text-secondary)]">
                      LTV: <span className="text-[var(--text-primary)] font-medium">{(selectedTask.ltv_total || 0).toLocaleString('ru-RU')} ₽</span>
                    </div>
                    <div className="text-xs text-[var(--text-secondary)]">
                      Ожидаемая сумма:{' '}
                      <span className="text-[var(--icon-accent)] font-semibold">
                        {selectedTask.expected_revenue.toLocaleString('ru-RU')} ₽
                      </span>
                    </div>
                    {selectedTask.financial_balance > 0 && (
                      <Badge variant="outline" className="gap-1 text-[11px] text-[#F59E0B] bg-[#F59E0B]/10 border-[#F59E0B]/30">
                        <Wallet size={12} strokeWidth={1.75} />
                        <span>Остаток: {selectedTask.financial_balance.toLocaleString('ru-RU')} ₽</span>
                      </Badge>
                    )}
                  </div>
                </div>

                {/* Highlighted AI Recommendation */}
                <div
                  className={`rounded-xl p-3.5 border flex items-start gap-3 ${
                    isCall
                      ? 'bg-[#4285F4]/10 border-[#4285F4]/30'
                      : 'bg-[#3B82F6]/10 border-[#3B82F6]/30'
                  }`}
                >
                  <div
                    className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                      isCall ? 'bg-[#4285F4]/20 text-[var(--icon-accent)]' : 'bg-[#3B82F6]/20 text-[#3B82F6]'
                    }`}
                  >
                    {isCall ? <PhoneCall size={16} strokeWidth={1.75} /> : <MessageSquare size={16} strokeWidth={1.75} />}
                  </div>
                  <div className="space-y-0.5 text-xs">
                    <div className={`font-semibold text-sm ${isCall ? 'text-[var(--icon-accent)]' : 'text-[#3B82F6]'}`}>
                      {isCall ? 'Позвонить клиенту' : 'Клиенту лучше написать'}
                    </div>
                    <div className="text-[var(--text-primary)] leading-relaxed">
                      <span className="text-[var(--text-secondary)]">Причина: </span>
                      {selectedTask.ai_rationale || selectedTask.reason}
                    </div>
                  </div>
                </div>

                {/* Ready Text / Script */}
                <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-4 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
                      <Sparkles size={14} strokeWidth={1.75} className={isCall ? 'text-[var(--icon-accent)]' : 'text-[#3B82F6]'} />
                      <span>{isCall ? 'Скрипт разговора оператору' : 'Готовое сообщение в мессенджер'}</span>
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void handleCopy(`main-${selectedTask.task_id}`, mainText)}
                      className="h-7 px-2.5 bg-[var(--bg-surface)] border-[var(--border-subtle)] text-[11px] text-[var(--text-primary)] gap-1.5"
                    >
                      {copiedKey === `main-${selectedTask.task_id}` ? (
                        <>
                          <Check size={12} strokeWidth={1.75} className="text-[#10B981]" />
                          <span className="text-[#10B981]">Скопировано</span>
                        </>
                      ) : (
                        <>
                          <Copy size={12} strokeWidth={1.75} />
                          <span>Скопировать текст</span>
                        </>
                      )}
                    </Button>
                  </div>
                  <div className="text-sm text-[var(--text-primary)] leading-relaxed">{mainText}</div>
                </div>

                <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs text-[var(--text-secondary)]">
                      {isCall ? 'Альтернатива для мессенджера' : 'Скрипт на случай звонка'}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        void handleCopy(
                          `sec-${selectedTask.task_id}`,
                          isCall ? msgText : selectedTask.call_script
                        )
                      }
                      className="text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] inline-flex items-center gap-1"
                    >
                      <Copy size={12} strokeWidth={1.75} />
                      <span>Копировать</span>
                    </button>
                  </div>
                  <div className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    {isCall ? msgText : selectedTask.call_script}
                  </div>
                </div>

                {!readOnly && (
                  <div className="space-y-3 pt-2 border-t border-[var(--border-subtle)]">
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={savingId === selectedTask.task_id || selectedTask.status === 'В работе'}
                        onClick={() =>
                          void updateTask(
                            selectedTask.task_id,
                            { status: 'В работе', notes: draftNotes[selectedTask.task_id] },
                            'Заявка взята в работу'
                          )
                        }
                        className="bg-[#F59E0B]/10 hover:bg-[#F59E0B]/20 border-[#F59E0B]/30 text-[#F59E0B] hover:text-[#F59E0B] text-xs"
                      >
                        Взять в работу
                      </Button>

                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={savingId === selectedTask.task_id || selectedTask.status === 'Не дозвон'}
                        onClick={() =>
                          void updateTask(
                            selectedTask.task_id,
                            { status: 'Не дозвон', notes: draftNotes[selectedTask.task_id] },
                            'Отмечено: Не дозвон'
                          )
                        }
                        className="bg-[#F43F5E]/10 hover:bg-[#F43F5E]/20 border-[#F43F5E]/30 text-[#F43F5E] hover:text-[#F43F5E] text-xs"
                      >
                        Не дозвон
                      </Button>

                      <Button
                        type="button"
                        size="sm"
                        disabled={savingId === selectedTask.task_id}
                        onClick={() => openBookingModal(selectedTask)}
                        className="gemini-gradient border-0 text-white font-semibold text-xs"
                      >
                        Записан в МИС
                      </Button>
                    </div>

                    <div className="flex flex-wrap items-center gap-2.5">
                      <Input
                        type="text"
                        value={draftNotes[selectedTask.task_id] ?? ''}
                        onChange={(e) =>
                          setDraftNotes((prev) => ({
                            ...prev,
                            [selectedTask.task_id]: e.target.value,
                          }))
                        }
                        placeholder="Заметка оператора (дата записи, договорённость)..."
                        className="flex-1 min-w-[200px] bg-[var(--bg-app)] border-[var(--border-subtle)] h-9 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/60"
                      />
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() =>
                          void updateTask(
                            selectedTask.task_id,
                            { notes: draftNotes[selectedTask.task_id] },
                            'Заметка сохранена'
                          )
                        }
                        disabled={savingId === selectedTask.task_id}
                        className="h-9 bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] text-xs"
                      >
                        Сохранить заметку
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
};
