import React, { useEffect, useState } from 'react';
import {
  ArrowUpRight,
  Activity,
  AlertTriangle,
  Sparkles,
  Stethoscope,
  TrendingUp,
  UserMinus,
  Users,
  Wallet,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { toast } from 'sonner';
import { apiRequest, downloadExcelFile } from '../api';
import { AnalyticsOverview, NavTab } from '../types';
import { Button } from '@/components/ui/button';
import { pluralVisits } from '@/lib/utils';

const PATIENT_FORMS: Record<string, string> = { one: 'пациент', few: 'пациента', many: 'пациентов', other: 'пациента' };
const pluralPatients = (n: number) => PATIENT_FORMS[new Intl.PluralRules('ru-RU').select(n)] ?? 'пациентов';

const PIE_COLORS = [
  'var(--chart-1)',
  'var(--chart-2)',
  'var(--chart-3)',
  'var(--chart-4)',
  'var(--chart-5)',
  'var(--chart-6)',
  'var(--chart-7)',
];

const DARK_TOOLTIP_STYLE: React.CSSProperties = {
  backgroundColor: 'var(--bg-surface)',
  borderColor: 'var(--border-subtle)',
  borderWidth: 1,
  borderStyle: 'solid',
  borderRadius: '8px',
  color: 'var(--text-primary)',
  fontSize: '12px',
};

const compactRub = new Intl.NumberFormat('ru-RU', { notation: 'compact', maximumFractionDigits: 1 });
const formatAxisRub = (v: number) => compactRub.format(v);
const formatTooltipRub = (v: number | string) =>
  typeof v === 'number' ? `${Math.round(v).toLocaleString('ru-RU')} ₽` : v;

interface AnalyticsViewProps {
  onNavigate?: (tab: NavTab) => void;
}

export const AnalyticsView: React.FC<AnalyticsViewProps> = ({ onNavigate }) => {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [roiConvPercent, setRoiConvPercent] = useState(12);
  const [loadError, setLoadError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await apiRequest<AnalyticsOverview>('/analytics/overview');
      setData(res);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Ошибка загрузки аналитики';
      setLoadError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleExport = async () => {
    setExporting(true);
    try {
      await downloadExcelFile('/analytics/export', 'ilfa_financial_report.xlsx');
      toast.success('Финансовый отчёт (.xlsx) скачан');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка экспорта отчёта');
    } finally {
      setExporting(false);
    }
  };

  if (!data) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-12 text-center text-sm text-[var(--text-secondary)] space-y-3"
      >
        {loading || !loadError ? (
          <span>Загрузка аналитики ClickHouse DWH + PostgreSQL…</span>
        ) : (
          <>
            <div className="text-danger">Не удалось загрузить аналитику: {loadError}</div>
            <Button type="button" variant="outline" size="sm" onClick={() => void load()}>
              Повторить загрузку
            </Button>
          </>
        )}
      </div>
    );
  }

  const recoverablePatients =
    data.one_time_churned_count + data.unfinished_count + data.churn_risk_count;
  // Минимальный чек 8 500 ₽ — консервативная оценка визита, если средний чек в DWH ниже
  const effectiveAvgCheck = Math.round(Math.max(data.avg_check, 8500));
  const projectedReturnedExact = recoverablePatients * (roiConvPercent / 100);
  const projectedRevenue = Math.round(projectedReturnedExact * effectiveAvgCheck);
  const projectedReturned = projectedReturnedExact.toLocaleString('ru-RU', {
    maximumFractionDigits: projectedReturnedExact < 10 ? 1 : 0,
  });

  return (
    <div className="space-y-6">
      <section className="arena-hero dusty-photo -mx-3 lg:-mx-6 -mt-5">
        <img
          src={`${import.meta.env.BASE_URL}photos/clinic.jpg`}
          alt="Кабинет клиники: пациент в кресле, врач смотрит снимок на мониторе"
          width={640}
          height={640}
        />
        <div className="arena-scrim" aria-hidden="true" />
        <div className="arena-content">
          <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-6">
            <h2 className="page-title">
              Экономика клиники,
              <br />
              сезонность и возврат
            </h2>
            <div className="flex gap-8 text-[15px] leading-snug">
              <p className="arena-fact">
                <ArrowUpRight size={18} strokeWidth={1.5} aria-hidden="true" />
                {pluralVisits(data.total_visits)}
                <br />в ClickHouse DWH
              </p>
              <p className="arena-fact">
                <ArrowUpRight size={18} strokeWidth={1.5} aria-hidden="true" />
                {data.total_patients.toLocaleString('ru-RU')} {pluralPatients(data.total_patients)}
                <br />в профилях 360°
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void handleExport()}
            disabled={exporting}
            className="arena-bar"
          >
            {exporting ? 'Формирование…' : 'Скачать финотчёт (.xlsx)'}
          </button>
        </div>
      </section>

      {/* Крупные цифры */}
      <section className="grid md:grid-cols-2 gap-x-12 gap-y-10 pt-8 pb-4">
        {(
          [
            [Math.round(data.total_revenue / 1000), 'тыс ₽ выручки', 'Все визиты из выгрузок МИС, загруженные в хранилище'],
            [Math.round(data.avg_ltv / 1000), 'тыс ₽ средний LTV', 'Сколько в среднем приносит один пациент за всё время'],
          ] as const
        ).map(([value, label, hint]) => (
          <div key={label} className="flex flex-wrap items-end gap-x-6 gap-y-4 min-w-0">
            <span className="big-crop" aria-label={`${value} ${label}`}>
              {value.toLocaleString('ru-RU')}
            </span>
            <div className="pb-1 min-w-0">
              <p className="big-label">{label}</p>
              <p className="text-[13px] leading-snug text-[var(--text-secondary)] mt-3 max-w-[26ch]">{hint}</p>
            </div>
          </div>
        ))}
      </section>

      {/* 5 KPI Cards */}
      <div className="ledger grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="truncate">Общая выручка</span>
            <Wallet size={16} strokeWidth={1.75} className="text-[var(--icon-accent)] shrink-0" />
          </div>
          <div className="text-lg xl:text-[19px] font-semibold text-[var(--text-primary)] tabular-nums whitespace-nowrap truncate" title={`${data.total_revenue.toLocaleString('ru-RU')} ₽`}>
            {Math.round(data.total_revenue).toLocaleString('ru-RU')} ₽
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] tabular-nums truncate">
            Ср. чек: {Math.round(data.avg_check).toLocaleString('ru-RU')} ₽
          </div>
        </div>

        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="truncate">Средний LTV</span>
            <Users size={16} strokeWidth={1.75} className="text-[var(--icon-accent)] shrink-0" />
          </div>
          <div className="text-lg xl:text-[19px] font-semibold text-[var(--text-primary)] tabular-nums whitespace-nowrap truncate" title={`${data.avg_ltv.toLocaleString('ru-RU')} ₽`}>
            {Math.round(data.avg_ltv).toLocaleString('ru-RU')} ₽
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] tabular-nums truncate">
            В базе: {data.total_patients.toLocaleString('ru-RU')} чел.
          </div>
        </div>

        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="truncate">Потенциал AI</span>
            <Sparkles size={16} strokeWidth={1.75} className="text-[var(--icon-accent)] shrink-0" />
          </div>
          <div className="text-lg xl:text-[19px] font-semibold text-[var(--icon-accent)] tabular-nums whitespace-nowrap truncate" title={`${data.potential_recovery_revenue.toLocaleString('ru-RU')} ₽`}>
            {Math.round(data.potential_recovery_revenue).toLocaleString('ru-RU')} ₽
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] truncate">Активные офферы</div>
        </div>

        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="truncate">Конверсия (ROI)</span>
            <TrendingUp size={16} strokeWidth={1.75} className="text-[var(--icon-accent)] shrink-0" />
          </div>
          <div className="text-lg xl:text-[19px] font-semibold text-[var(--text-primary)] tabular-nums whitespace-nowrap">
            {data.call_conversion_rate}%
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] tabular-nums truncate">
            Возвращено: {Math.round(data.recovered_revenue).toLocaleString('ru-RU')} ₽
          </div>
        </div>

        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="truncate">Пустые визиты</span>
            <Activity size={16} strokeWidth={1.75} className="text-warn shrink-0" />
          </div>
          <div className="text-lg xl:text-[19px] font-semibold text-warn tabular-nums whitespace-nowrap">
            {data.empty_visits_rate}%
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] tabular-nums truncate">
            Без чека: {data.empty_visits.toLocaleString('ru-RU')}
          </div>
        </div>
      </div>

      {/* Clinical Cohorts */}
      <div className="ledger grid grid-cols-2 lg:grid-cols-4">
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Пришли 1 раз и пропали</span>
            <UserMinus size={16} strokeWidth={1.75} className="text-warn" />
          </div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1.5 tabular-nums">
            {data.one_time_churned_count.toLocaleString('ru-RU')}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">1 визит, &gt; 90 дн. без возврата</div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Незавершённое лечение</span>
            <AlertTriangle size={16} strokeWidth={1.75} className="text-warn" />
          </div>
          <div className="text-xl font-semibold text-warn mt-1.5 tabular-nums">
            {data.unfinished_count.toLocaleString('ru-RU')}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">Коронки, сканы, элайнеры, остатки</div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Пациенты с имплантами</span>
            <Stethoscope size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
          </div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1.5 tabular-nums">
            {data.implant_patients_count.toLocaleString('ru-RU')}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">Триггер контроля и гигиены</div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Только профгигиена</span>
            <Sparkles size={16} strokeWidth={1.75} className="text-info" />
          </div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1.5 tabular-nums">
            {data.hygiene_only_count.toLocaleString('ru-RU')}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">Потенциал чекапа скрытого кариеса</div>
        </div>
      </div>

      {/* Interactive ROI Calculator */}
      <section className="arena-hero arena-roi dusty-photo -mx-3 lg:-mx-6">
        <img
          src={`${import.meta.env.BASE_URL}photos/chart.jpg`}
          alt="Ортодонтическая схема зубов и стоматологическое зеркало"
          width={736}
          height={981}
          className="object-[center_40%]"
        />
        <div className="arena-scrim" aria-hidden="true" />
      <div className="arena-content negative">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              <TrendingUp size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
              <span className="arena-h3">Калькулятор возврата пациентов</span>
            </div>
            <p className="text-xs text-[var(--text-secondary)] mt-0.5 tabular-nums">
              База к возврату из DWH: {recoverablePatients.toLocaleString('ru-RU')} пациентов × ср. чек {effectiveAvgCheck.toLocaleString('ru-RU')} ₽
            </p>
          </div>
          <div className="text-right tabular-nums">
            <div className="text-xs text-[var(--text-secondary)]">Прогноз доп. выручки</div>
            <div className="font-display text-[clamp(2rem,4vw,3.25rem)] leading-none font-medium tracking-tight text-[var(--icon-accent)] mt-2">
              +{projectedRevenue.toLocaleString('ru-RU')} ₽
            </div>
            <div className="text-[11px] text-[var(--text-secondary)]">
              ≈{projectedReturned} возвращённых пациентов
            </div>
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="text-[var(--text-secondary)]">Целевая конверсия возврата (5% – 25%)</span>
            <span className="text-[var(--icon-accent)] font-semibold tabular-nums">{roiConvPercent}%</span>
          </div>
          <input
            type="range"
            aria-label="Целевая конверсия возврата, %"
            min={5}
            max={25}
            step={1}
            value={roiConvPercent}
            onChange={(e) => setRoiConvPercent(Number(e.target.value))}
            className="w-full accent-brand cursor-pointer"
          />
        </div>
      </div>
      </section>

      {/* AI Action Plan */}
      {onNavigate && (
        <div className="arena-dark p-6 lg:p-8 flex flex-wrap items-center justify-between gap-6">
          <figure className="dusty-photo w-[118px] h-[150px] shrink-0 rounded-[4px] hidden sm:block">
            <img
              src={`${import.meta.env.BASE_URL}photos/doctor.jpg`}
              alt="Врач работает со снимком пациента за компьютером"
              width={236}
              height={314}
            />
          </figure>
          <div className="space-y-1 flex-1 min-w-[16rem]">
            <div className="flex items-center gap-2 text-sm font-medium text-[var(--icon-accent)]">
              <Sparkles size={16} strokeWidth={1.75} />
              <span>Оперативный план возврата пациентов</span>
            </div>
            <p className="text-xs text-[var(--text-secondary)] tabular-nums">
              Незавершённое лечение ({data.unfinished_count}) приоритизировано на звонок,
              разовые и гигиена ({data.one_time_churned_count + data.hygiene_only_count}) — на мягкие сообщения.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              onClick={() => onNavigate('offers')}
              className="brand-fill border-0 font-medium text-xs"
            >
              Модерация AI-офферов
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => onNavigate('call_center')}
              className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] text-xs"
            >
              Очередь колл-центра
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => onNavigate('patients')}
              className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] text-xs"
            >
              База 360°
            </Button>
          </div>
        </div>
      )}

      {/* 4 Dark Recharts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">Сезонность: выручка по месяцам</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.monthly_revenue}>
                <CartesianGrid vertical={false} stroke="var(--border-subtle)" />
                <XAxis dataKey="month" stroke="var(--text-secondary)" fontSize={11} />
                <YAxis stroke="var(--text-secondary)" fontSize={11} tickFormatter={formatAxisRub} />
                <Tooltip contentStyle={DARK_TOOLTIP_STYLE} itemStyle={{ color: 'var(--text-primary)' }} formatter={formatTooltipRub} cursor={{ fill: 'var(--bg-elevated)' }} />
                <Bar dataKey="revenue" name="Выручка" fill="var(--chart-ink)" radius={[3, 3, 0, 0]} maxBarSize={56} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">Сегменты пациентов (RFM)</h3>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.rfm_distribution}
                  dataKey="count"
                  nameKey="segment"
                  cx="50%"
                  cy="50%"
                  innerRadius={42}
                  outerRadius={70}
                  paddingAngle={3}
                >
                  {data.rfm_distribution.map((_, idx) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={DARK_TOOLTIP_STYLE} itemStyle={{ color: 'var(--text-primary)' }} cursor={{ fill: 'var(--bg-elevated)' }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-1.5">
            {data.rfm_distribution.map((item, idx) => (
              <div key={item.segment} className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-2 text-[var(--text-secondary)]">
                  <span
                    className="w-2.5 h-2.5 rounded-full shrink-0"
                    style={{ backgroundColor: PIE_COLORS[idx % PIE_COLORS.length] }}
                  />
                  <span className="truncate">{item.segment}</span>
                </div>
                <span className="text-[var(--text-primary)] font-medium tabular-nums">
                  {item.count.toLocaleString('ru-RU')}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">ABC услуг: выручка по направлениям</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.top_categories} layout="vertical" margin={{ left: 25, right: 20 }}>
                <CartesianGrid vertical={false} stroke="var(--border-subtle)" />
                <XAxis type="number" stroke="var(--text-secondary)" fontSize={11} tickFormatter={formatAxisRub} />
                <YAxis type="category" dataKey="category" stroke="var(--text-secondary)" fontSize={11} width={160} />
                <Tooltip contentStyle={DARK_TOOLTIP_STYLE} itemStyle={{ color: 'var(--text-primary)' }} formatter={formatTooltipRub} cursor={{ fill: 'var(--bg-elevated)' }} />
                <Bar dataKey="revenue" name="Выручка" fill="var(--chart-ink)" radius={[0, 3, 3, 0]} maxBarSize={22} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">
            Воронка возврата (Офферы → Одобрено → Записано в МИС)
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.return_funnel} layout="vertical" margin={{ left: 20, right: 20 }}>
                <CartesianGrid vertical={false} stroke="var(--border-subtle)" />
                <XAxis type="number" stroke="var(--text-secondary)" fontSize={11} />
                <YAxis type="category" dataKey="stage" stroke="var(--text-secondary)" fontSize={11} width={150} />
                <Tooltip contentStyle={DARK_TOOLTIP_STYLE} itemStyle={{ color: 'var(--text-primary)' }} cursor={{ fill: 'var(--bg-elevated)' }} />
                <Bar dataKey="count" name="Количество" fill="var(--chart-1)" radius={[0, 3, 3, 0]} maxBarSize={22} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Top Services + Top Doctors */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-[var(--border-subtle)] text-sm font-medium text-[var(--text-primary)]">
            ТОП самых прибыльных услуг
          </div>
          <div className="divide-y divide-[var(--border-subtle)] text-xs max-h-[300px] overflow-y-auto">
            {data.top_services.map((s) => (
              <div key={s.service_name} className="px-5 py-3 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="text-[var(--text-primary)] font-medium truncate">{s.service_name}</div>
                  <div className="text-[var(--text-secondary)] mt-0.5 tabular-nums">{s.category} • {s.count} шт.</div>
                </div>
                <div className="text-[var(--icon-accent)] font-semibold shrink-0 tabular-nums">
                  {s.revenue.toLocaleString('ru-RU')} ₽
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-[var(--border-subtle)] text-sm font-medium text-[var(--text-primary)]">
            Экономика врачей (выручка и визиты)
          </div>
          <div className="divide-y divide-[var(--border-subtle)] text-xs max-h-[300px] overflow-y-auto">
            {data.top_doctors.map((d) => (
              <div key={d.doctor_name} className="px-5 py-3 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="text-[var(--text-primary)] font-medium truncate">{d.doctor_name}</div>
                  <div className="text-[var(--text-secondary)] mt-0.5 tabular-nums">{pluralVisits(d.visits_count)}</div>
                </div>
                <div className="text-[var(--text-primary)] font-semibold shrink-0 tabular-nums">
                  {d.revenue.toLocaleString('ru-RU')} ₽
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
