import React, { useEffect, useMemo, useState } from 'react';
import {
  Check,
  CheckCheck,
  ChevronLeft,
  ChevronRight,
  Download,
  Edit3,
  ExternalLink,
  Flame,
  MessageSquare,
  PhoneCall,
  Search,
  ShieldCheck,
  Sparkles,
  Wand2,
  X,
} from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest, downloadExcelFile } from '../api';
import { formatPatientName } from '@/lib/utils';
import { AiOffer, OffersSummary } from '../types';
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
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';

const STATUS_BADGE: Record<AiOffer['status'], string> = {
  Draft: 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30',
  Approved: 'bg-[#10B981]/15 text-[#10B981] border-[#10B981]/30',
  Rejected: 'bg-[#F43F5E]/15 text-[#F43F5E] border-[#F43F5E]/30',
};

const PAGE_SIZE = 25;

interface OffersViewProps {
  onOpenPatient?: (patientId: string) => void;
  onDataChanged?: () => void;
}

export const OffersView: React.FC<OffersViewProps> = ({ onOpenPatient, onDataChanged }) => {
  const [offers, setOffers] = useState<AiOffer[]>([]);
  const [summary, setSummary] = useState<OffersSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'Draft' | 'Approved' | 'Rejected'>('Draft');
  const [actionFilter, setActionFilter] = useState<'ALL' | 'call' | 'message'>('ALL');
  const [priorityFilter, setPriorityFilter] = useState<'ALL' | 'high' | 'medium' | 'normal'>('ALL');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [selectedOfferId, setSelectedOfferId] = useState<string | null>(null);

  const [editingOffer, setEditingOffer] = useState<AiOffer | null>(null);
  const [editOfferText, setEditOfferText] = useState('');
  const [editCallScript, setEditCallScript] = useState('');
  const [editAction, setEditAction] = useState<'call' | 'message'>('call');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [exporting, setExporting] = useState(false);

  const [genModalOpen, setGenModalOpen] = useState(false);
  const [genSegment, setGenSegment] = useState('ALL');
  const [genLimit, setGenLimit] = useState(15);
  const [generating, setGenerating] = useState(false);

  const loadOffers = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set('limit', '1000');
      if (statusFilter !== 'ALL') params.set('status', statusFilter);
      if (actionFilter !== 'ALL') params.set('action', actionFilter);
      if (priorityFilter !== 'ALL') params.set('priority', priorityFilter);
      if (search.trim()) params.set('search', search.trim());

      const [listRes, summaryRes] = await Promise.all([
        apiRequest<AiOffer[]>(`/offers?${params.toString()}`),
        apiRequest<OffersSummary>('/offers/summary'),
      ]);
      setOffers(listRes);
      setSummary(summaryRes);
      setPage(1);
      if (listRes.length > 0) {
        setSelectedOfferId((prev) =>
          prev && listRes.some((o) => o.offer_id === prev) ? prev : listRes[0].offer_id
        );
      } else {
        setSelectedOfferId(null);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки офферов');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadOffers();
  }, [statusFilter, actionFilter, priorityFilter]);

  const totalPages = Math.max(1, Math.ceil(offers.length / PAGE_SIZE));
  const pagedOffers = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE;
    return offers.slice(start, start + PAGE_SIZE);
  }, [offers, page]);

  const selectedOffer = useMemo(
    () => offers.find((o) => o.offer_id === selectedOfferId) || pagedOffers[0] || null,
    [offers, pagedOffers, selectedOfferId]
  );

  const openEditModal = (offer: AiOffer) => {
    setEditingOffer(offer);
    setEditOfferText(offer.offer_text);
    setEditCallScript(offer.call_script);
    setEditAction(offer.recommended_action || 'call');
  };

  const saveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingOffer) return;
    setBusyId(editingOffer.offer_id);
    try {
      await apiRequest<AiOffer>(`/offers/${editingOffer.offer_id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          offer_text: editOfferText,
          call_script: editCallScript,
          recommended_action: editAction,
        }),
      });
      toast.success('Оффер обновлён');
      setEditingOffer(null);
      await loadOffers();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения оффера');
    } finally {
      setBusyId(null);
    }
  };

  const handleApprove = async (offerId: string) => {
    setBusyId(offerId);
    try {
      await apiRequest<AiOffer>(`/offers/${offerId}/approve`, { method: 'POST' });
      toast.success('Оффер одобрен и передан оператору');
      await loadOffers();
      onDataChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка одобрения');
    } finally {
      setBusyId(null);
    }
  };

  const handleReject = async (offerId: string) => {
    setBusyId(offerId);
    try {
      await apiRequest<AiOffer>(`/offers/${offerId}/reject`, { method: 'POST' });
      toast.info('Оффер отклонён');
      await loadOffers();
      onDataChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка отклонения');
    } finally {
      setBusyId(null);
    }
  };

  const handleBulkApprove = async () => {
    setBulkBusy(true);
    try {
      const res = await apiRequest<{ approved_count: number; tasks_created: number }>('/offers/approve-bulk', {
        method: 'POST',
        body: JSON.stringify({
          recommended_action: actionFilter,
          priority: priorityFilter,
          limit: 200,
        }),
      });
      toast.success(
        `Одобрено: ${res.approved_count} офферов. Передано оператору: ${res.tasks_created} заявок`
      );
      await loadOffers();
      onDataChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка массового одобрения');
    } finally {
      setBulkBusy(false);
    }
  };

  const handleGenerateSegment = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    try {
      const res = await apiRequest<{
        generated_count: number;
        skipped_dnd: number;
        skipped_existing: number;
      }>('/offers/generate-segment', {
        method: 'POST',
        body: JSON.stringify({ rfm_segment: genSegment, limit: genLimit }),
      });
      toast.success(
        `Сгенерировано ${res.generated_count} AI-офферов (DND пропущено: ${res.skipped_dnd})`
      );
      setGenModalOpen(false);
      setStatusFilter('Draft');
      await loadOffers();
      onDataChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка генерации офферов');
    } finally {
      setGenerating(false);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      await downloadExcelFile('/offers/export', 'ilfa_offers_mailing.xlsx');
      toast.success('Файл рассылки (.xlsx) скачан');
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
            Модерация AI-офферов (Human-in-the-Loop)
          </h2>
          <p className="text-sm text-[var(--text-secondary)] mt-0.5">
            Персональные предложения с проверкой 152-ФЗ и передачей в Колл-центр
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            type="button"
            variant="outline"
            onClick={() => setGenModalOpen(true)}
            className="bg-[var(--bg-surface)] hover:bg-[var(--bg-elevated)] border-[#4285F4]/40 text-[var(--icon-accent)] hover:text-[var(--icon-accent)] text-xs gap-2 h-9"
          >
            <Wand2 size={16} strokeWidth={1.75} />
            <span>Сгенерировать офферы (AI)</span>
          </Button>

          {(summary?.draft ?? 0) > 0 && (
            <Button
              type="button"
              onClick={() => void handleBulkApprove()}
              disabled={bulkBusy}
              className="gemini-gradient border-0 text-white font-medium text-xs gap-2 h-9"
            >
              <CheckCheck size={16} strokeWidth={1.75} />
              <span>{bulkBusy ? 'Передача...' : 'Одобрить до 200'}</span>
            </Button>
          )}

          <Button
            type="button"
            variant="outline"
            onClick={() => void handleExport()}
            disabled={exporting}
            className="bg-[var(--bg-surface)] hover:bg-[var(--bg-elevated)] border-[var(--border-subtle)] hover:border-[var(--border-hover)] text-[var(--text-primary)] text-xs gap-2 h-9"
          >
            <Download size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
            <span>{exporting ? 'Формирование...' : 'Скачать .xlsx'}</span>
          </Button>
        </div>
      </div>

      {/* Generate Segment Dialog */}
      <Dialog open={genModalOpen} onOpenChange={setGenModalOpen}>
        <DialogContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)] sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Сгенерировать AI-офферы для сегмента</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              LLM (Ollama / API Fallback) сформирует персональные тексты с соблюдением 152-ФЗ
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleGenerateSegment} className="space-y-4">
            <div className="space-y-1.5">
              <Label className="text-xs text-[var(--text-secondary)]">Сегмент пациентов</Label>
              <Select value={genSegment} onValueChange={setGenSegment}>
                <SelectTrigger className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)]">
                  <SelectItem value="ALL">Все сегменты (приоритет по LTV)</SelectItem>
                  <SelectItem value="VIP (регулярные)">VIP (регулярные)</SelectItem>
                  <SelectItem value="VIP (риск оттока)">VIP (риск оттока)</SelectItem>
                  <SelectItem value="Разовые (пропали)">Пришёл 1 раз и пропал</SelectItem>
                  <SelectItem value="Риск оттока">Риск оттока / Спящие</SelectItem>
                  <SelectItem value="Требуют внимания">Требуют внимания</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="gen-limit" className="text-xs text-[var(--text-secondary)]">
                Количество пациентов (1–100)
              </Label>
              <Input
                id="gen-limit"
                type="number"
                min={1}
                max={100}
                value={genLimit}
                onChange={(e) => setGenLimit(Math.max(1, Math.min(100, Number(e.target.value))))}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)] tabular-nums"
              />
            </div>
            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setGenModalOpen(false)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
              >
                Отмена
              </Button>
              <Button
                type="submit"
                disabled={generating}
                className="gemini-gradient border-0 text-white font-medium"
              >
                {generating ? 'Генерация...' : 'Запустить AI'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Edit Offer Dialog */}
      <Dialog open={Boolean(editingOffer)} onOpenChange={(open) => !open && setEditingOffer(null)}>
        <DialogContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)] sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>Редактирование AI-оффера</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              {editingOffer?.patient_name || editingOffer?.patient_id}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={saveEdit} className="space-y-4">
            <div className="space-y-1.5">
              <Label className="text-xs text-[var(--text-secondary)]">Рекомендуемый канал</Label>
              <Select value={editAction} onValueChange={(v) => setEditAction(v as 'call' | 'message')}>
                <SelectTrigger className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)]">
                  <SelectItem value="call">Позвонить (Колл-центр)</SelectItem>
                  <SelectItem value="message">Лучше написать (Мессенджер)</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-[var(--text-secondary)]">Что написать клиенту</Label>
              <Textarea
                rows={3}
                value={editOfferText}
                onChange={(e) => setEditOfferText(e.target.value)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-[var(--text-secondary)]">Скрипт звонка оператору</Label>
              <Textarea
                rows={3}
                value={editCallScript}
                onChange={(e) => setEditCallScript(e.target.value)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>
            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setEditingOffer(null)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
              >
                Отмена
              </Button>
              <Button
                type="submit"
                disabled={busyId === editingOffer?.offer_id}
                className="gemini-gradient border-0 text-white font-medium"
              >
                Сохранить
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Compact KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl px-4 py-3">
          <div className="text-xs text-[var(--text-secondary)]">Черновики (Draft)</div>
          <div className="text-xl font-semibold text-[#F59E0B] mt-1 tabular-nums">{summary?.draft ?? 0}</div>
        </div>
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl px-4 py-3">
          <div className="text-xs text-[var(--text-secondary)]">Одобрено оператору</div>
          <div className="text-xl font-semibold text-[#10B981] mt-1 tabular-nums">{summary?.approved ?? 0}</div>
        </div>
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl px-4 py-3">
          <div className="text-xs text-[var(--text-secondary)]">Канал по ИИ</div>
          <div className="text-sm font-semibold text-[var(--text-primary)] mt-1.5 tabular-nums">
            {summary?.call_recommended ?? 0} звонок • {summary?.message_recommended ?? 0} чат
          </div>
        </div>
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl px-4 py-3">
          <div className="text-xs text-[var(--text-secondary)]">Потенциал выручки</div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
            {(summary?.potential_revenue ?? 0).toLocaleString('ru-RU')} ₽
          </div>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-3 flex flex-wrap items-center gap-3">
        <Tabs value={statusFilter} onValueChange={(v) => setStatusFilter(v as typeof statusFilter)}>
          <TabsList className="bg-[var(--bg-app)] border border-[var(--border-subtle)] h-9 p-1">
            <TabsTrigger value="Draft" className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white">
              Черновики
            </TabsTrigger>
            <TabsTrigger value="Approved" className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white">
              Одобренные
            </TabsTrigger>
            <TabsTrigger value="Rejected" className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white">
              Отклонённые
            </TabsTrigger>
            <TabsTrigger value="ALL" className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white">
              Все
            </TabsTrigger>
          </TabsList>
        </Tabs>

        <Select value={actionFilter} onValueChange={(v) => setActionFilter(v as typeof actionFilter)}>
          <SelectTrigger className="w-[140px] h-9 bg-[var(--bg-app)] border-[var(--border-subtle)] text-xs text-[var(--text-primary)]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)]">
            <SelectItem value="ALL">Все каналы</SelectItem>
            <SelectItem value="call">Позвонить</SelectItem>
            <SelectItem value="message">Написать</SelectItem>
          </SelectContent>
        </Select>

        <Select value={priorityFilter} onValueChange={(v) => setPriorityFilter(v as typeof priorityFilter)}>
          <SelectTrigger className="w-[150px] h-9 bg-[var(--bg-app)] border-[var(--border-subtle)] text-xs text-[var(--text-primary)]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)]">
            <SelectItem value="ALL">Любой приоритет</SelectItem>
            <SelectItem value="high">Высокий</SelectItem>
            <SelectItem value="medium">Средний</SelectItem>
            <SelectItem value="normal">Обычный</SelectItem>
          </SelectContent>
        </Select>

        <div className="relative flex-1 min-w-[180px]">
          <Search size={16} strokeWidth={1.75} className="text-[var(--text-secondary)] absolute left-3 top-1/2 -translate-y-1/2" />
          <Input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void loadOffers();
            }}
            placeholder="Поиск по ФИО или триггеру..."
            className="bg-[var(--bg-app)] border-[var(--border-subtle)] pl-9 h-9 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/60"
          />
        </div>
      </div>

      {/* Bounded Split-View */}
      {loading ? (
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-12 text-center text-sm text-[var(--text-secondary)]">
          Загрузка AI-офферов...
        </div>
      ) : offers.length === 0 ? (
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-12 text-center text-sm text-[var(--text-secondary)]">
          По выбранному фильтру офферов нет. Нажмите «Сгенерировать офферы (AI)», чтобы создать новые.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-[calc(100vh-22.5rem)] min-h-[460px]">
          {/* Left: Compact Paginated List */}
          <div className="lg:col-span-5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl flex flex-col overflow-hidden h-full">
            <div className="px-4 py-2.5 border-b border-[var(--border-subtle)] flex items-center justify-between text-xs text-[var(--text-secondary)] shrink-0">
              <span>Очередь офферов</span>
              <span className="tabular-nums">{offers.length}</span>
            </div>

            <div className="flex-1 overflow-y-auto divide-y divide-[var(--border-subtle)]">
              {pagedOffers.map((o) => {
                const active = selectedOffer?.offer_id === o.offer_id;
                const isCall = o.recommended_action === 'call';
                return (
                  <button
                    key={o.offer_id}
                    type="button"
                    onClick={() => setSelectedOfferId(o.offer_id)}
                    className={`w-full text-left px-4 py-3 transition-colors space-y-1.5 ${
                      active ? 'bg-[var(--bg-elevated)] border-l-2 border-l-[#4285F4]' : 'hover:bg-[var(--bg-elevated)]/50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-sm text-[var(--text-primary)] truncate">
                        {formatPatientName(o.patient_name, o.patient_id)}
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
                      <span className="text-[var(--text-secondary)] truncate">{o.trigger_reason || o.rfm_segment}</span>
                      <Badge variant="outline" className={`shrink-0 text-[10px] ${STATUS_BADGE[o.status]}`}>
                        {o.status}
                      </Badge>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-[var(--text-secondary)] tabular-nums">
                      <span>{o.rfm_segment}</span>
                      <span className="text-[var(--icon-accent)] font-medium">
                        {o.estimated_revenue.toLocaleString('ru-RU')} ₽
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>

            {totalPages > 1 && (
              <div className="px-3 py-2 border-t border-[var(--border-subtle)] flex items-center justify-between text-xs text-[var(--text-secondary)] tabular-nums shrink-0 bg-[var(--bg-surface)]">
                <span>
                  {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, offers.length)} из {offers.length}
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

          {/* Right: Active Offer Detail */}
          {selectedOffer && (() => {
            const isCall = selectedOffer.recommended_action === 'call';
            return (
              <div className="lg:col-span-7 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-5 overflow-y-auto h-full space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-4 pb-3 border-b border-[var(--border-subtle)]">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[var(--text-primary)] font-semibold text-base">
                        {formatPatientName(selectedOffer.patient_name, selectedOffer.patient_id)}
                      </span>
                      <Badge variant="outline" className={`text-[11px] ${STATUS_BADGE[selectedOffer.status]}`}>
                        {selectedOffer.status}
                      </Badge>
                      {selectedOffer.priority === 'high' && (
                        <Badge
                          variant="outline"
                          className="gap-1 text-[11px] bg-[#F43F5E]/15 text-[#F43F5E] border-[#F43F5E]/30"
                        >
                          <Flame size={12} strokeWidth={1.75} />
                          <span>Срочно</span>
                        </Badge>
                      )}
                      {onOpenPatient && (
                        <button
                          type="button"
                          onClick={() => onOpenPatient(selectedOffer.patient_id)}
                          className="inline-flex items-center gap-1 text-xs text-[var(--icon-accent)] hover:underline"
                        >
                          <ExternalLink size={12} strokeWidth={1.75} />
                          <span>Профиль 360°</span>
                        </button>
                      )}
                    </div>
                    <div className="text-xs text-[var(--text-secondary)] tabular-nums">
                      {selectedOffer.patient_phone || 'тел. не указан'} • {selectedOffer.rfm_segment} • LTV:{' '}
                      {(selectedOffer.ltv_total || 0).toLocaleString('ru-RU')} ₽
                    </div>
                  </div>

                  <div className="text-right">
                    <div className="text-xs text-[var(--text-secondary)]">Потенциал визита</div>
                    <div className="text-lg font-semibold text-[var(--icon-accent)] tabular-nums">
                      {selectedOffer.estimated_revenue.toLocaleString('ru-RU')} ₽
                    </div>
                  </div>
                </div>

                <div className="bg-[#4285F4]/5 border border-[#4285F4]/20 rounded-xl px-3.5 py-2.5 text-xs flex items-start gap-2">
                  <Sparkles size={16} strokeWidth={1.75} className="text-[var(--icon-accent)] shrink-0 mt-0.5" />
                  <div>
                    <span className="text-[var(--icon-accent)] font-medium">Триггер: {selectedOffer.trigger_reason}. </span>
                    <span className="text-[var(--text-primary)]">{selectedOffer.ai_rationale}</span>
                  </div>
                </div>

                <div className="space-y-3">
                  <div
                    className={`bg-[var(--bg-app)] border rounded-xl p-3.5 space-y-1 ${
                      !isCall ? 'border-[#3B82F6]/40' : 'border-[var(--border-subtle)]'
                    }`}
                  >
                    <div className="text-xs font-medium text-[#3B82F6]">Что написать клиенту</div>
                    <div className="text-sm text-[var(--text-primary)] leading-relaxed">{selectedOffer.offer_text}</div>
                  </div>
                  <div
                    className={`bg-[var(--bg-app)] border rounded-xl p-3.5 space-y-1 ${
                      isCall ? 'border-[#4285F4]/40' : 'border-[var(--border-subtle)]'
                    }`}
                  >
                    <div className="text-xs font-medium text-[var(--icon-accent)]">Скрипт звонка оператору</div>
                    <div className="text-sm text-[var(--text-primary)] leading-relaxed">{selectedOffer.call_script}</div>
                  </div>
                </div>

                <details className="text-xs text-[var(--text-secondary)]">
                  <summary className="cursor-pointer inline-flex items-center gap-1.5 hover:text-[var(--text-primary)] select-none">
                    <ShieldCheck size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
                    <span>Показать промпт 152-ФЗ (обезличенный контекст)</span>
                  </summary>
                  <div className="mt-2 bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-3 text-[var(--text-secondary)] font-mono">
                    {selectedOffer.anonymized_prompt}
                  </div>
                </details>

                <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[var(--border-subtle)]">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => openEditModal(selectedOffer)}
                    className="bg-[var(--bg-app)] hover:bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)] text-xs gap-1.5"
                  >
                    <Edit3 size={14} strokeWidth={1.75} />
                    <span>Редактировать</span>
                  </Button>
                  {selectedOffer.status !== 'Approved' && (
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => void handleApprove(selectedOffer.offer_id)}
                      disabled={busyId === selectedOffer.offer_id}
                      className="gemini-gradient border-0 text-white font-medium text-xs gap-1.5"
                    >
                      <Check size={14} strokeWidth={1.75} />
                      <span>Одобрить и передать оператору</span>
                    </Button>
                  )}
                  {selectedOffer.status !== 'Rejected' && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void handleReject(selectedOffer.offer_id)}
                      disabled={busyId === selectedOffer.offer_id}
                      className="bg-[#F43F5E]/10 hover:bg-[#F43F5E]/20 border-[#F43F5E]/30 text-[#F43F5E] hover:text-[#F43F5E] text-xs gap-1.5"
                    >
                      <X size={14} strokeWidth={1.75} />
                      <span>Отклонить</span>
                    </Button>
                  )}
                </div>
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
};
