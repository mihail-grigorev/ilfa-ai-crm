import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Edit3,
  MessageSquare,
  Phone,
  PhoneCall,
  Plus,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  User as UserIcon,
  Wallet,
} from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest } from '../api';
import { formatPatientName } from '@/lib/utils';
import { CallTask, PatientDetail, PatientSummary, RoleType } from '../types';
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
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet';
import { Switch } from '@/components/ui/switch';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';

const PAGE_SIZE = 25;

interface PatientsViewProps {
  initialPatientId?: string | null;
  onClearInitialPatient?: () => void;
  onDataChanged?: () => void;
  userRole?: RoleType;
}

export const PatientsView: React.FC<PatientsViewProps> = ({
  initialPatientId,
  onClearInitialPatient,
  onDataChanged,
  userRole = 'operator',
}) => {
  const canEditPatients = userRole === 'admin' || userRole === 'director';
  const canDeletePatients = userRole === 'admin';
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [rfmFilter, setRfmFilter] = useState('ALL');
  const [dndOnly, setDndOnly] = useState(false);
  const [unfinishedOnly, setUnfinishedOnly] = useState(false);
  const [page, setPage] = useState(1);

  const [sheetOpen, setSheetOpen] = useState(false);
  const [selectedDetail, setSelectedDetail] = useState<PatientDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [drawerTab, setDrawerTab] = useState<'overview' | 'visits' | 'comms'>('overview');
  const [generatingOffer, setGeneratingOffer] = useState(false);

  // Create / Edit Patient Dialog
  const [createOpen, setCreateOpen] = useState(false);
  const [editingPatientId, setEditingPatientId] = useState<string | null>(null);
  const [formFio, setFormFio] = useState('');
  const [formPhone, setFormPhone] = useState('');
  const [formRfm, setFormRfm] = useState('Новые');
  const [formNotes, setFormNotes] = useState('');
  const [savingPatient, setSavingPatient] = useState(false);

  // 2FA Delete Patient Dialog
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null);
  const [deleteEmailHint, setDeleteEmailHint] = useState('');
  const [deleteCode, setDeleteCode] = useState('');
  const [deletingPatient, setDeletingPatient] = useState(false);

  const loadPatients = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set('limit', '250');
      if (search.trim()) params.set('search', search.trim());
      if (rfmFilter !== 'ALL') params.set('rfm_segment', rfmFilter);
      if (dndOnly) params.set('dnd_only', 'true');
      if (unfinishedOnly) params.set('unfinished_only', 'true');

      const data = await apiRequest<PatientSummary[]>(`/patients?${params.toString()}`);
      setPatients(data);
      setPage(1);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки пациентов');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadPatients();
  }, [rfmFilter, dndOnly, unfinishedOnly]);

  const openPatient = async (patientId: string) => {
    setSheetOpen(true);
    setDetailLoading(true);
    setDrawerTab('overview');
    try {
      const detail = await apiRequest<PatientDetail>(`/patients/${patientId}`);
      setSelectedDetail(detail);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки профиля');
      setSheetOpen(false);
    } finally {
      setDetailLoading(false);
    }
  };

  const openCreateDialog = () => {
    setEditingPatientId(null);
    setFormFio('');
    setFormPhone('');
    setFormRfm('Новые');
    setFormNotes('');
    setCreateOpen(true);
  };

  const openEditDialog = (detail: PatientDetail) => {
    setEditingPatientId(detail.profile.patient_id);
    setFormFio(detail.profile.full_name);
    setFormPhone(detail.profile.phone || '');
    setFormRfm(detail.profile.rfm_segment);
    setFormNotes(detail.admin_notes || '');
    setCreateOpen(true);
  };

  const handleSavePatient = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingPatient(true);
    try {
      if (editingPatientId) {
        await apiRequest<PatientSummary>(`/patients/${editingPatientId}`, {
          method: 'PATCH',
          body: JSON.stringify({
            full_name: formFio,
            phone: formPhone || null,
            rfm_segment: formRfm,
            admin_notes: formNotes || null,
          }),
        });
        toast.success('Данные клиента обновлены');
        if (sheetOpen) {
          const updated = await apiRequest<PatientDetail>(`/patients/${editingPatientId}`);
          setSelectedDetail(updated);
        }
      } else {
        await apiRequest<PatientSummary>('/patients', {
          method: 'POST',
          body: JSON.stringify({
            full_name: formFio,
            phone: formPhone || null,
            rfm_segment: formRfm,
            admin_notes: formNotes || null,
          }),
        });
        toast.success(`Клиент ${formFio} создан`);
      }
      setCreateOpen(false);
      await loadPatients();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения клиента');
    } finally {
      setSavingPatient(false);
    }
  };

  const handleRequestDeletePatient = async (patientId: string, fullName: string) => {
    try {
      const res = await apiRequest<{ status: string; email: string; expires_in_seconds: number }>(
        `/patients/${patientId}/request-delete`,
        { method: 'POST' }
      );
      setDeleteTarget({ id: patientId, name: fullName });
      setDeleteEmailHint(res.email);
      setDeleteCode('');
      setDeleteDialogOpen(true);
      toast.info(`Код подтверждения отправлен на ${res.email}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось запросить код удаления');
    }
  };

  const handleConfirmDeletePatient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!deleteTarget) return;
    setDeletingPatient(true);
    try {
      await apiRequest(
        `/patients/${deleteTarget.id}?confirmation_code=${encodeURIComponent(deleteCode.trim())}`,
        { method: 'DELETE' }
      );
      toast.success(`Клиент «${deleteTarget.name}» удалён из PostgreSQL и ClickHouse`);
      setDeleteDialogOpen(false);
      setDeleteTarget(null);
      setSheetOpen(false);
      setSelectedDetail(null);
      await loadPatients();
      onDataChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка удаления клиента');
    } finally {
      setDeletingPatient(false);
    }
  };

  const handleCreateAiTask = async (patientId: string) => {
    setGeneratingOffer(true);
    try {
      const task = await apiRequest<CallTask>(`/patients/${patientId}/generate-offer`, {
        method: 'POST',
      });
      toast.success(
        `AI-заявка создана (${task.recommended_action === 'call' ? 'Позвонить' : 'Написать'})`
      );
      const updated = await apiRequest<PatientDetail>(`/patients/${patientId}`);
      setSelectedDetail(updated);
      setDrawerTab('comms');
      onDataChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось создать заявку');
    } finally {
      setGeneratingOffer(false);
    }
  };

  useEffect(() => {
    if (initialPatientId) {
      void openPatient(initialPatientId);
      onClearInitialPatient?.();
    }
  }, [initialPatientId]);

  const totalPages = Math.max(1, Math.ceil(patients.length / PAGE_SIZE));
  const pagedPatients = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE;
    return patients.slice(start, start + PAGE_SIZE);
  }, [patients, page]);

  const hasActiveCallTask = Boolean(
    selectedDetail?.call_tasks.some((t) => t.status !== 'Записан в МИС')
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-[var(--text-primary)] tracking-tight">
            Пациенты — Профили 360°
          </h2>
        </div>
        <div className="flex items-center gap-2.5">
          <div className="text-xs text-[var(--text-secondary)] bg-[var(--bg-surface)] border border-[var(--border-subtle)] px-3 py-1.5 rounded-xl tabular-nums">
            Найдено: <span className="text-[var(--text-primary)] font-medium">{patients.length.toLocaleString('ru-RU')}</span>
          </div>
          {canEditPatients && (
            <Button
              type="button"
              onClick={openCreateDialog}
              className="gemini-gradient border-0 text-white font-medium text-xs gap-1.5 h-9"
            >
              <Plus size={16} strokeWidth={1.75} />
              <span>Добавить клиента</span>
            </Button>
          )}
        </div>
      </div>

      {/* 2FA Delete Patient Dialog */}
      <Dialog open={deleteDialogOpen} onOpenChange={setDeleteDialogOpen}>
        <DialogContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)] sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Подтверждение удаления (2FA)</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              На почту <span className="text-[var(--text-primary)] font-medium">{deleteEmailHint}</span> отправлен 6-значный код для удаления клиента «{deleteTarget?.name}».
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleConfirmDeletePatient} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="del-code" className="text-xs text-[var(--text-secondary)]">
                Код подтверждения из письма (TTL 5 мин)
              </Label>
              <Input
                id="del-code"
                type="text"
                required
                minLength={6}
                maxLength={6}
                value={deleteCode}
                onChange={(e) => setDeleteCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                placeholder="000000"
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-center text-lg tracking-[0.35em] font-mono text-[var(--text-primary)]"
              />
            </div>
            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setDeleteDialogOpen(false)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
              >
                Отмена
              </Button>
              <Button
                type="submit"
                disabled={deletingPatient || deleteCode.length !== 6}
                className="bg-[#F43F5E] hover:bg-[#E11D48] text-white font-medium"
              >
                {deletingPatient ? 'Удаление...' : 'Подтвердить удаление'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Create / Edit Patient Dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)] sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{editingPatientId ? 'Редактировать клиента' : 'Новый клиент'}</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              Карточка пациента в базе IlfaSystem
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSavePatient} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="pat-fio" className="text-xs text-[var(--text-secondary)]">
                ФИО пациента
              </Label>
              <Input
                id="pat-fio"
                type="text"
                required
                minLength={2}
                value={formFio}
                onChange={(e) => setFormFio(e.target.value)}
                placeholder="Петрова Елена Сергеевна"
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label htmlFor="pat-phone" className="text-xs text-[var(--text-secondary)]">
                  Телефон
                </Label>
                <Input
                  id="pat-phone"
                  type="text"
                  value={formPhone}
                  onChange={(e) => setFormPhone(e.target.value)}
                  placeholder="+7 999 123-45-67"
                  className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
                />
              </div>

              <div className="space-y-1.5">
                <Label className="text-xs text-[var(--text-secondary)]">RFM-сегмент</Label>
                <Select value={formRfm} onValueChange={setFormRfm}>
                  <SelectTrigger className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)]">
                    <SelectItem value="Новые">Новые</SelectItem>
                    <SelectItem value="Лояльные">Лояльные</SelectItem>
                    <SelectItem value="VIP (регулярные)">VIP (регулярные)</SelectItem>
                    <SelectItem value="VIP (риск оттока)">VIP (риск оттока)</SelectItem>
                    <SelectItem value="Требуют внимания">Требуют внимания</SelectItem>
                    <SelectItem value="Риск оттока">Риск оттока</SelectItem>
                    <SelectItem value="Разовые (пропали)">Разовые (пропали)</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="pat-notes" className="text-xs text-[var(--text-secondary)]">
                Заметка
              </Label>
              <Input
                id="pat-notes"
                type="text"
                value={formNotes}
                onChange={(e) => setFormNotes(e.target.value)}
                placeholder="Комментарий администратора..."
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setCreateOpen(false)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
              >
                Отмена
              </Button>
              <Button
                type="submit"
                disabled={savingPatient}
                className="gemini-gradient border-0 text-white font-medium"
              >
                {savingPatient ? 'Сохранение...' : editingPatientId ? 'Сохранить' : 'Создать'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* RFM Segmentation Pills */}
      <div className="flex flex-wrap items-center gap-2">
        {[
          'ALL',
          'VIP (регулярные)',
          'VIP (риск оттока)',
          'Лояльные',
          'Новые',
          'Требуют внимания',
          'Риск оттока',
          'Разовые (пропали)',
        ].map((seg) => {
          const active = rfmFilter === seg;
          return (
            <button
              key={seg}
              type="button"
              onClick={() => setRfmFilter(seg)}
              className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                active
                  ? 'gemini-gradient text-white border-transparent'
                  : 'bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-subtle)] hover:text-[var(--text-primary)] hover:border-[var(--border-hover)]'
              }`}
            >
              {seg === 'ALL' ? 'Все сегменты' : seg}
            </button>
          );
        })}
      </div>

      {/* Filters */}
      <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search size={16} strokeWidth={1.75} className="text-[var(--text-secondary)] absolute left-3 top-1/2 -translate-y-1/2" />
          <Input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void loadPatients();
            }}
            placeholder="Поиск по ФИО, телефону или ID..."
            className="bg-[var(--bg-app)] border-[var(--border-subtle)] focus-visible:ring-[#4285F4] pl-9 h-9 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/60"
          />
        </div>

        <Select value={rfmFilter} onValueChange={setRfmFilter}>
          <SelectTrigger className="w-[210px] h-9 bg-[var(--bg-app)] border-[var(--border-subtle)] text-xs text-[var(--text-primary)]">
            <SelectValue placeholder="Все RFM-сегменты" />
          </SelectTrigger>
          <SelectContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)]">
            <SelectItem value="ALL">Все RFM-сегменты</SelectItem>
            <SelectItem value="VIP (регулярные)">VIP (регулярные)</SelectItem>
            <SelectItem value="VIP (риск оттока)">VIP (риск оттока)</SelectItem>
            <SelectItem value="Лояльные">Лояльные</SelectItem>
            <SelectItem value="Разовые (пропали)">Разовые (пропали)</SelectItem>
            <SelectItem value="Требуют внимания">Требуют внимания</SelectItem>
            <SelectItem value="Риск оттока">Риск оттока</SelectItem>
            <SelectItem value="Новые">Новые</SelectItem>
          </SelectContent>
        </Select>

        <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-[var(--bg-app)] border border-[var(--border-subtle)]">
          <Switch
            id="dnd-only-switch"
            checked={dndOnly}
            onCheckedChange={setDndOnly}
            className="data-[state=checked]:bg-[#F43F5E]"
          />
          <Label htmlFor="dnd-only-switch" className="text-xs text-[var(--text-primary)] cursor-pointer">
            Только DND
          </Label>
        </div>

        <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-[var(--bg-app)] border border-[var(--border-subtle)]">
          <Switch
            id="unfinished-only-switch"
            checked={unfinishedOnly}
            onCheckedChange={setUnfinishedOnly}
            className="data-[state=checked]:bg-[#F59E0B]"
          />
          <Label htmlFor="unfinished-only-switch" className="text-xs text-[var(--text-primary)] cursor-pointer">
            Незавершённое лечение
          </Label>
        </div>

        <Button
          type="button"
          onClick={() => void loadPatients()}
          className="h-9 px-4 gemini-gradient border-0 text-white font-medium text-xs"
        >
          Найти
        </Button>
      </div>

      {/* Table */}
      <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl overflow-hidden flex flex-col">
        <div className="max-h-[calc(100vh-20rem)] overflow-y-auto">
          <Table>
            <TableHeader className="sticky top-0 bg-[var(--bg-surface)] z-10">
              <TableRow className="border-[var(--border-subtle)] hover:bg-transparent">
                <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">Пациент</TableHead>
                <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">RFM-сегмент</TableHead>
                <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">LTV / Визиты</TableHead>
                <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">AI-флаги</TableHead>
                <TableHead className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">Последний визит</TableHead>
                <TableHead className="w-8"></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading ? (
                <TableRow className="border-[var(--border-subtle)] hover:bg-transparent">
                  <TableCell colSpan={6} className="py-10 text-center text-[var(--text-secondary)]">
                    Загрузка базы пациентов...
                  </TableCell>
                </TableRow>
              ) : patients.length === 0 ? (
                <TableRow className="border-[var(--border-subtle)] hover:bg-transparent">
                  <TableCell colSpan={6} className="py-10 text-center text-[var(--text-secondary)]">
                    Пациенты по заданным фильтрам не найдены
                  </TableCell>
                </TableRow>
              ) : (
                pagedPatients.map((p) => (
                  <TableRow
                    key={p.patient_id}
                    onClick={() => void openPatient(p.patient_id)}
                    className="border-[var(--border-subtle)] hover:bg-[var(--bg-elevated)]/80 cursor-pointer"
                  >
                    <TableCell>
                      <div className="font-medium text-[var(--text-primary)]">
                        {formatPatientName(p.full_name, p.patient_id)}
                      </div>
                      <div className="text-xs text-[var(--text-secondary)] flex items-center gap-2 mt-0.5 tabular-nums">
                        <span className="font-mono opacity-75">{p.patient_id}</span>
                        <span>•</span>
                        <span>{p.phone || 'Телефон не указан'}</span>
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant="outline"
                        className={`text-[11px] font-normal ${
                          p.rfm_segment.includes('VIP')
                            ? 'bg-[#4285F4]/15 text-[var(--icon-accent)] border-[#4285F4]/30'
                            : p.rfm_segment.includes('Риск')
                            ? 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30'
                            : 'bg-[var(--bg-app)] text-[var(--text-primary)] border-[var(--border-subtle)]'
                        }`}
                      >
                        {p.rfm_segment}
                      </Badge>
                    </TableCell>
                    <TableCell className="tabular-nums">
                      <div className="font-medium text-[var(--text-primary)]">
                        {p.ltv_total.toLocaleString('ru-RU')} ₽
                      </div>
                      <div className="text-xs text-[var(--text-secondary)]">{p.total_visits} визитов</div>
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1.5">
                        {p.is_dnd_active && (
                          <Badge
                            variant="outline"
                            className="gap-1 text-[11px] bg-[#F43F5E]/15 text-[#F43F5E] border-[#F43F5E]/30"
                          >
                            <ShieldAlert size={14} strokeWidth={1.75} />
                            <span>DND до {p.do_not_disturb_until}</span>
                          </Badge>
                        )}
                        {p.unfinished_treatment && (
                          <Badge
                            variant="outline"
                            className="gap-1 text-[11px] bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30"
                          >
                            <AlertCircle size={14} strokeWidth={1.75} />
                            <span>Незаверш. лечение</span>
                          </Badge>
                        )}
                        {p.financial_balance > 0 && (
                          <Badge
                            variant="outline"
                            className="gap-1 text-[11px] tabular-nums bg-[#4285F4]/15 text-[var(--icon-accent)] border-[#4285F4]/30"
                          >
                            <Wallet size={14} strokeWidth={1.75} />
                            <span>Остаток {p.financial_balance.toLocaleString('ru-RU')} ₽</span>
                          </Badge>
                        )}
                        {p.needs_hygiene && !p.is_dnd_active && (
                          <Badge
                            variant="outline"
                            className="gap-1 text-[11px] bg-[#3B82F6]/15 text-[#3B82F6] border-[#3B82F6]/30"
                          >
                            <Sparkles size={14} strokeWidth={1.75} />
                            <span>Профгигиена</span>
                          </Badge>
                        )}
                        {p.recommended_action === 'call' && !p.is_dnd_active && (
                          <Badge
                            variant="outline"
                            className="gap-1 text-[11px] bg-[#4285F4]/15 text-[var(--icon-accent)] border-[#4285F4]/30"
                          >
                            <PhoneCall size={14} strokeWidth={1.75} />
                            <span>Позвонить</span>
                          </Badge>
                        )}
                        {p.recommended_action === 'message' && !p.is_dnd_active && (
                          <Badge
                            variant="outline"
                            className="gap-1 text-[11px] bg-[#3B82F6]/15 text-[#3B82F6] border-[#3B82F6]/30"
                          >
                            <MessageSquare size={14} strokeWidth={1.75} />
                            <span>Написать</span>
                          </Badge>
                        )}
                      </div>
                    </TableCell>
                    <TableCell className="text-xs text-[var(--text-secondary)] tabular-nums">
                      {p.last_visit_date || '—'}
                    </TableCell>
                    <TableCell className="text-right">
                      <ChevronRight size={16} strokeWidth={1.75} className="text-[var(--text-secondary)] inline" />
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-[var(--border-subtle)] px-4 py-3 text-xs text-[var(--text-secondary)] tabular-nums">
            <span>
              Показано {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, patients.length)} из {patients.length}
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
                <ChevronLeft size={16} strokeWidth={1.75} />
              </Button>
              <span className="text-[var(--text-primary)] font-medium">
                Стр. {page} / {totalPages}
              </span>
              <Button
                type="button"
                variant="outline"
                size="icon"
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                className="h-7 w-7 bg-[var(--bg-app)] border-[var(--border-subtle)]"
              >
                <ChevronRight size={16} strokeWidth={1.75} />
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Patient 360 Sheet (600px) */}
      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent
          side="right"
          className="w-full sm:max-w-[600px] bg-[var(--bg-elevated)] border-l border-[var(--border-subtle)] overflow-y-auto p-6"
        >
          {detailLoading || !selectedDetail ? (
            <div className="py-20 text-center text-sm text-[var(--text-secondary)]">
              Загрузка карточки 360°...
            </div>
          ) : (
            <div className="space-y-5">
              <SheetHeader className="pb-4 border-b border-[var(--border-subtle)] text-left">
                <div className="flex items-start justify-between gap-3 pr-8">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-11 h-11 rounded-2xl bg-[#4285F4]/10 border border-[#4285F4]/30 flex items-center justify-center text-[var(--icon-accent)] shrink-0">
                      <UserIcon size={20} strokeWidth={1.75} />
                    </div>
                    <div className="min-w-0">
                      <SheetTitle className="text-lg font-semibold text-[var(--text-primary)] truncate">
                        {formatPatientName(selectedDetail.profile.full_name, selectedDetail.profile.patient_id)}
                      </SheetTitle>
                      <SheetDescription className="text-xs text-[var(--text-secondary)] flex items-center gap-3 mt-0.5 tabular-nums">
                        <span className="font-mono">{selectedDetail.profile.patient_id}</span>
                        <span className="inline-flex items-center gap-1">
                          <Phone size={12} strokeWidth={1.75} />
                          {selectedDetail.profile.phone || 'Телефон не указан'}
                        </span>
                      </SheetDescription>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {canEditPatients && (
                      <Button
                        type="button"
                        variant="outline"
                        size="icon"
                        title="Редактировать клиента"
                        onClick={() => openEditDialog(selectedDetail)}
                        className="h-8 w-8 bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        <Edit3 size={14} strokeWidth={1.75} />
                      </Button>
                    )}
                    {canDeletePatients && (
                      <Button
                        type="button"
                        variant="outline"
                        size="icon"
                        title="Удалить клиента (2FA по email)"
                        onClick={() =>
                          void handleRequestDeletePatient(
                            selectedDetail.profile.patient_id,
                            selectedDetail.profile.full_name
                          )
                        }
                        className="h-8 w-8 bg-[#F43F5E]/10 border-[#F43F5E]/30 text-[#F43F5E] hover:bg-[#F43F5E]/20"
                      >
                        <Trash2 size={14} strokeWidth={1.75} />
                      </Button>
                    )}
                  </div>
                </div>
              </SheetHeader>

              <Tabs value={drawerTab} onValueChange={(v) => setDrawerTab(v as typeof drawerTab)}>
                <TabsList className="w-full bg-[var(--bg-app)] border border-[var(--border-subtle)] p-1 h-auto grid grid-cols-3">
                  <TabsTrigger
                    value="overview"
                    className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white data-[state=active]:font-medium"
                  >
                    Обзор и AI
                  </TabsTrigger>
                  <TabsTrigger
                    value="visits"
                    className="text-xs tabular-nums data-[state=active]:gemini-gradient data-[state=active]:text-white data-[state=active]:font-medium"
                  >
                    История визитов ({selectedDetail.visits.length})
                  </TabsTrigger>
                  <TabsTrigger
                    value="comms"
                    className="text-xs tabular-nums data-[state=active]:gemini-gradient data-[state=active]:text-white data-[state=active]:font-medium"
                  >
                    Коммуникации ({selectedDetail.offers.length + selectedDetail.call_tasks.length})
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="overview" className="space-y-4 mt-4">
                  <div className="grid grid-cols-3 gap-3">
                    <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-3.5">
                      <div className="text-xs text-[var(--text-secondary)]">LTV пациента</div>
                      <div className="text-lg font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
                        {selectedDetail.profile.ltv_total.toLocaleString('ru-RU')} ₽
                      </div>
                    </div>
                    <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-3.5">
                      <div className="text-xs text-[var(--text-secondary)]">RFM-сегмент</div>
                      <div className="text-sm font-medium text-[var(--icon-accent)] mt-1.5">
                        {selectedDetail.profile.rfm_segment}
                      </div>
                    </div>
                    <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-3.5">
                      <div className="text-xs text-[var(--text-secondary)]">Баланс / Остаток</div>
                      <div className="text-lg font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
                        {selectedDetail.profile.financial_balance.toLocaleString('ru-RU')} ₽
                      </div>
                    </div>
                  </div>

                  <div className="bg-[#4285F4]/5 border border-[#4285F4]/25 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="text-xs space-y-0.5">
                      <div className="text-[var(--icon-accent)] font-medium">Персональная заявка оператору</div>
                      <div className="text-[var(--text-secondary)]">
                        {hasActiveCallTask
                          ? 'По данному клиенту уже есть активная заявка в Колл-центре'
                          : 'AI-анализ (152-ФЗ) и передача заявки в Колл-центр'}
                      </div>
                    </div>
                    {hasActiveCallTask ? (
                      <Badge
                        variant="outline"
                        className="gap-1.5 py-1.5 px-3 text-xs bg-[#10B981]/15 text-[#10B981] border-[#10B981]/30"
                      >
                        <CheckCircle2 size={15} strokeWidth={1.75} />
                        <span>Заявка уже создана</span>
                      </Badge>
                    ) : (
                      <Button
                        type="button"
                        disabled={generatingOffer || selectedDetail.profile.is_dnd_active}
                        onClick={() => void handleCreateAiTask(selectedDetail.profile.patient_id)}
                        className="gemini-gradient border-0 text-white font-medium text-xs gap-1.5 h-9"
                      >
                        <Sparkles size={16} strokeWidth={1.75} />
                        <span>
                          {generatingOffer
                            ? 'Генерация...'
                            : selectedDetail.profile.is_dnd_active
                            ? 'Заблокировано DND'
                            : 'Создать AI-заявку оператору'}
                        </span>
                      </Button>
                    )}
                  </div>

                  {selectedDetail.flags.length > 0 ? (
                    <div className="space-y-2.5">
                      <h4 className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                        AI-флаги (PII Guard + LLM)
                      </h4>
                      <div className="space-y-2">
                        {selectedDetail.flags.map((f) => (
                          <div
                            key={f.flag_id}
                            className={`p-3.5 rounded-xl border text-xs space-y-1 ${
                              f.do_not_disturb_until
                                ? 'bg-[#F43F5E]/10 border-[#F43F5E]/30 text-[#F43F5E]'
                                : 'bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)]'
                            }`}
                          >
                            <div className="font-medium">{f.inferred_context}</div>
                            <div className="text-[11px] opacity-80 tabular-nums">
                              Визит #{f.source_visit_id} • DND: {f.do_not_disturb_until || 'нет'} • Незаверш. лечение:{' '}
                              {f.unfinished_treatment ? 'Да' : 'Нет'}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-4 text-xs text-[var(--text-secondary)]">
                      Активных AI-флагов пока нет.
                    </div>
                  )}
                </TabsContent>

                <TabsContent value="visits" className="space-y-2.5 mt-4">
                  {selectedDetail.visits.length === 0 ? (
                    <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-6 text-center text-xs text-[var(--text-secondary)]">
                      Визиты не найдены
                    </div>
                  ) : (
                    selectedDetail.visits.map((v) => (
                      <div key={v.visit_id} className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-4 space-y-2">
                        <div className="flex items-center justify-between text-xs tabular-nums">
                          <div className="flex items-center gap-2 text-[var(--text-primary)] font-medium">
                            <Calendar size={14} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
                            <span>{v.visit_date}</span>
                            <span className="text-[var(--text-secondary)]">• Визит #{v.visit_id}</span>
                            <Badge variant="outline" className="text-[10px] bg-[var(--bg-surface)] border-[var(--border-subtle)] text-[var(--text-secondary)]">
                              {v.source_layer}
                            </Badge>
                          </div>
                          <span className="font-semibold text-[var(--text-primary)]">
                            {v.total_sum.toLocaleString('ru-RU')} ₽
                          </span>
                        </div>
                        {v.items.length > 0 && (
                          <div className="space-y-1 pt-1 border-t border-[var(--border-subtle)]">
                            {v.items.map((it, idx) => (
                              <div key={idx} className="flex justify-between text-xs text-[var(--text-secondary)] tabular-nums">
                                <span>
                                  {it.service_name} ({it.doctor_name})
                                </span>
                                <span>{it.line_sum.toLocaleString('ru-RU')} ₽</span>
                              </div>
                            ))}
                          </div>
                        )}
                        {v.raw_comment && (
                          <div className="text-xs text-[#F59E0B] bg-[#F59E0B]/10 border border-[#F59E0B]/25 rounded-lg px-2.5 py-1.5">
                            Комментарий: {v.raw_comment}
                          </div>
                        )}
                      </div>
                    ))
                  )}
                </TabsContent>

                <TabsContent value="comms" className="space-y-4 mt-4">
                  <div className="space-y-2">
                    <h4 className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                      Заявки оператора ({selectedDetail.call_tasks.length})
                    </h4>
                    {selectedDetail.call_tasks.length === 0 ? (
                      <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-4 text-xs text-[var(--text-secondary)]">
                        Заявок в Колл-центре нет
                      </div>
                    ) : (
                      selectedDetail.call_tasks.map((t) => (
                        <div key={t.task_id} className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-3.5 space-y-1.5 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-medium text-[var(--text-primary)]">
                              {t.recommended_action === 'call' ? 'Позвонить' : 'Написать'} • {t.reason}
                            </span>
                            <Badge variant="outline" className="text-[11px] text-[var(--icon-accent)] border-[#4285F4]/30">
                              {t.status}
                            </Badge>
                          </div>
                          <div className="text-[var(--text-secondary)]">{t.message_text || t.call_script}</div>
                        </div>
                      ))
                    )}
                  </div>

                  <div className="space-y-2">
                    <h4 className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                      AI-офферы ({selectedDetail.offers.length})
                    </h4>
                    {selectedDetail.offers.length === 0 ? (
                      <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-4 text-xs text-[var(--text-secondary)]">
                        AI-офферов нет
                      </div>
                    ) : (
                      selectedDetail.offers.map((o) => (
                        <div key={o.offer_id} className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-xl p-3.5 space-y-1.5 text-xs">
                          <div className="flex justify-between">
                            <span className="font-medium text-[var(--text-primary)]">{o.trigger_reason}</span>
                            <Badge variant="outline" className="text-[11px] text-[var(--icon-accent)] border-[#4285F4]/30">
                              {o.status}
                            </Badge>
                          </div>
                          <div className="text-[var(--text-secondary)]">{o.offer_text}</div>
                        </div>
                      ))
                    )}
                  </div>
                </TabsContent>
              </Tabs>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
};
