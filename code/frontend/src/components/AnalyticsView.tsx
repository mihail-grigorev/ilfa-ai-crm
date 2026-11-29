import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Download,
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

const PIE_COLORS = ['#4285F4', '#3B82F6', '#F59E0B', '#F43F5E', '#A78BFA', '#64748B', '#EC4899'];

const DARK_TOOLTIP_STYLE: React.CSSProperties = {
  backgroundColor: 'var(--bg-elevated)',
  borderColor: 'var(--border-subtle)',
  borderWidth: 1,
  borderStyle: 'solid',
  borderRadius: '12px',
  color: 'var(--text-primary)',
  fontSize: '12px',
};

interface AnalyticsViewProps {
  onNavigate?: (tab: NavTab) => void;
}

export const AnalyticsView: React.FC<AnalyticsViewProps> = ({ onNavigate }) => {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [roiConvPercent, setRoiConvPercent] = useState(12);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const res = await apiRequest<AnalyticsOverview>('/analytics/overview');
        setData(res);
      } catch (err) {
        toast.error(err instanceof Error ? err.message : 'Ошибка загрузки аналитики');
      } finally {
        setLoading(false);
      }
    };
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

  if (loading || !data) {
    return (
      <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-12 text-center text-sm text-[var(--text-secondary)]">
        Загрузка аналитики ClickHouse DWH + PostgreSQL...
      </div>
    );
  }

  const recoverablePatients =
    data.one_time_churned_count + data.unfinished_count + data.churn_risk_count;
  const effectiveAvgCheck = Math.max(data.avg_check, 8500);
  const projectedRevenue = Math.round(
    recoverablePatients * (roiConvPercent / 100) * effectiveAvgCheck
  );
  const projectedReturned = Math.round(recoverablePatients * (roiConvPercent / 100));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-[var(--text-primary)] tracking-tight">
            Экономика клиники, сезонность и ROI возврата
          </h2>
          <p className="text-sm text-[var(--text-secondary)] mt-0.5 tabular-nums">
            ClickHouse DWH ({data.total_visits.toLocaleString('ru-RU')} визитов • {data.total_patients.toLocaleString('ru-RU')} пациентов)
          </p>
        </div>
        <Button
          type="button"
          onClick={() => void handleExport()}
          disabled={exporting}
          className="gemini-gradient border-0 text-white font-medium text-xs gap-2 h-9"
        >
          <Download size={16} strokeWidth={1.75} />
          <span>{exporting ? 'Формирование...' : 'Скачать финотчёт (.xlsx)'}</span>
        </Button>
      </div>

      {/* 5 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-3.5">
        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4 space-y-2">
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

        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4 space-y-2">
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

        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="truncate">Потенциал AI</span>
            <Sparkles size={16} strokeWidth={1.75} className="text-[var(--icon-accent)] shrink-0" />
          </div>
          <div className="text-lg xl:text-[19px] font-semibold text-[var(--icon-accent)] tabular-nums whitespace-nowrap truncate" title={`${data.potential_recovery_revenue.toLocaleString('ru-RU')} ₽`}>
            {Math.round(data.potential_recovery_revenue).toLocaleString('ru-RU')} ₽
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] truncate">Активные офферы</div>
        </div>

        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4 space-y-2">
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

        <div className="min-w-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="truncate">Пустые визиты</span>
            <Activity size={16} strokeWidth={1.75} className="text-[#F59E0B] shrink-0" />
          </div>
          <div className="text-lg xl:text-[19px] font-semibold text-[#F59E0B] tabular-nums whitespace-nowrap">
            {data.empty_visits_rate}%
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] tabular-nums truncate">
            Без чека: {data.empty_visits.toLocaleString('ru-RU')}
          </div>
        </div>
      </div>

      {/* Clinical Cohorts */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Пришли 1 раз и пропали</span>
            <UserMinus size={16} strokeWidth={1.75} className="text-[#F59E0B]" />
          </div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1.5 tabular-nums">
            {data.one_time_churned_count.toLocaleString('ru-RU')}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">1 визит, &gt; 90 дн. без возврата</div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Незавершённое лечение</span>
            <AlertTriangle size={16} strokeWidth={1.75} className="text-[#F59E0B]" />
          </div>
          <div className="text-xl font-semibold text-[#F59E0B] mt-1.5 tabular-nums">
            {data.unfinished_count.toLocaleString('ru-RU')}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">Коронки, сканы, элайнеры, остатки</div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Пациенты с имплантами</span>
            <Stethoscope size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
          </div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1.5 tabular-nums">
            {data.implant_patients_count.toLocaleString('ru-RU')}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">Триггер контроля и гигиены</div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Только профгигиена</span>
            <Sparkles size={16} strokeWidth={1.75} className="text-[#3B82F6]" />
          </div>
          <div className="text-xl font-semibold text-[var(--text-primary)] mt-1.5 tabular-nums">
            {data.hygiene_only_count.toLocaleString('ru-RU')}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">Потенциал чекапа скрытого кариеса</div>
        </div>
      </div>

      {/* Interactive ROI Calculator */}
      <div className="bg-[var(--bg-surface)] border border-[#4285F4]/30 rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              <TrendingUp size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" />
              <span>Интерактивный ROI-калькулятор возврата</span>
            </div>
            <p className="text-xs text-[var(--text-secondary)] mt-0.5 tabular-nums">
              База к возврату из DWH: {recoverablePatients.toLocaleString('ru-RU')} пациентов × ср. чек {effectiveAvgCheck.toLocaleString('ru-RU')} ₽
            </p>
          </div>
          <div className="text-right tabular-nums">
            <div className="text-xs text-[var(--text-secondary)]">Прогноз доп. выручки</div>
            <div className="text-2xl font-semibold text-[var(--icon-accent)]">
              +{projectedRevenue.toLocaleString('ru-RU')} ₽
            </div>
            <div className="text-[11px] text-[var(--text-secondary)]">
              ~{projectedReturned.toLocaleString('ru-RU')} возвращённых пациентов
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
            min={5}
            max={25}
            step={1}
            value={roiConvPercent}
            onChange={(e) => setRoiConvPercent(Number(e.target.value))}
            className="w-full accent-[#4285F4] cursor-pointer"
          />
        </div>
      </div>

      {/* AI Action Plan */}
      {onNavigate && (
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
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
              className="gemini-gradient border-0 text-white font-medium text-xs"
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
        <div className="lg:col-span-2 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">Сезонность: выручка по месяцам</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.monthly_revenue}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                <XAxis dataKey="month" stroke="var(--text-secondary)" fontSize={11} />
                <YAxis stroke="var(--text-secondary)" fontSize={11} tickFormatter={(v) => `${Math.round(v / 1000000)}M`} />
                <Tooltip contentStyle={DARK_TOOLTIP_STYLE} itemStyle={{ color: 'var(--text-primary)' }} />
                <Bar dataKey="revenue" name="Выручка (₽)" fill="#4285F4" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-5 space-y-4">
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
                <Tooltip contentStyle={DARK_TOOLTIP_STYLE} itemStyle={{ color: 'var(--text-primary)' }} />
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
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">ABC услуг: выручка по направлениям</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.top_categories} layout="vertical" margin={{ left: 25, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                <XAxis type="number" stroke="var(--text-secondary)" fontSize={11} tickFormatter={(v) => `${Math.round(v / 1000000)}M`} />
                <YAxis type="category" dataKey="category" stroke="var(--text-secondary)" fontSize={11} width={160} />
                <Tooltip contentStyle={DARK_TOOLTIP_STYLE} itemStyle={{ color: 'var(--text-primary)' }} />
                <Bar dataKey="revenue" name="Выручка (₽)" fill="#3B82F6" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">
            Воронка возврата (Офферы → Одобрено → Записано в МИС)
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.return_funnel} layout="vertical" margin={{ left: 20, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                <XAxis type="number" stroke="var(--text-secondary)" fontSize={11} />
                <YAxis type="category" dataKey="stage" stroke="var(--text-secondary)" fontSize={11} width={150} />
                <Tooltip contentStyle={DARK_TOOLTIP_STYLE} itemStyle={{ color: 'var(--text-primary)' }} />
                <Bar dataKey="count" name="Количество" fill="#4285F4" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Top Services + Top Doctors */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl overflow-hidden">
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

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl overflow-hidden">
          <div className="px-5 py-4 border-b border-[var(--border-subtle)] text-sm font-medium text-[var(--text-primary)]">
            Экономика врачей (выручка и визиты)
          </div>
          <div className="divide-y divide-[var(--border-subtle)] text-xs max-h-[300px] overflow-y-auto">
            {data.top_doctors.map((d) => (
              <div key={d.doctor_name} className="px-5 py-3 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="text-[var(--text-primary)] font-medium truncate">{d.doctor_name}</div>
                  <div className="text-[var(--text-secondary)] mt-0.5 tabular-nums">{d.visits_count} визитов</div>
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
