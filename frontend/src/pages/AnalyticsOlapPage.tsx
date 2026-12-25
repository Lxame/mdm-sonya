import { useCallback, useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Database, Download, ShieldAlert } from 'lucide-react';
import { api, ApiError, formatDateTime, formatMoney } from '../api/client';
import { StorageBadge } from '../components/StatusBadge';
import type { AnalyticsSummary, PickupOrderItem, QuarterlyPoint, TopCategory } from '../types';

export function AnalyticsOlapPage() {
  const [year, setYear] = useState(2026);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [quarterly, setQuarterly] = useState<QuarterlyPoint[]>([]);
  const [topCategories, setTopCategories] = useState<TopCategory[]>([]);
  const [expiring, setExpiring] = useState<PickupOrderItem[]>([]);
  const [forbidden, setForbidden] = useState(false);
  const [runningEtl, setRunningEtl] = useState(false);
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const showMsg = (type: 'ok' | 'err', text: string) => {
    setToast({ type, text });
    window.setTimeout(() => setToast(null), 4500);
  };

  const loadAnalytics = useCallback(async () => {
    try {
      const [sum, q, top, exp] = await Promise.all([
        api.getAnalyticsSummary(year),
        api.getAnalyticsQuarterly(year),
        api.getTopCategories(year, 5),
        api.getExpiringRegistry(),
      ]);
      setSummary(sum);
      setQuarterly(q);
      setTopCategories(top);
      setExpiring(exp);
      setForbidden(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setForbidden(true);
      } else {
        showMsg('err', err instanceof Error ? err.message : 'Ошибка загрузки OLAP-аналитики');
      }
    }
  }, [year]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const handleRunEtl = async () => {
    setRunningEtl(true);
    try {
      const res = await api.runEtl();
      await loadAnalytics();
      showMsg(
        'ok',
        `ETL завершён: загружено ${res.facts_loaded} строк фактов по ${res.closed_orders_count} закрытым заказам (итого ${formatMoney(res.total_revenue)}).`,
      );
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка запуска ETL');
    } finally {
      setRunningEtl(false);
    }
  };

  if (forbidden) {
    return (
      <div className="bg-white border border-rose-200 rounded-2xl p-10 text-center max-w-lg mx-auto mt-12 shadow-sm">
        <ShieldAlert className="w-12 h-12 text-rose-500 mx-auto mb-3" />
        <h2 className="text-lg font-bold text-slate-900">Доступ заблокирован (HTTP 403 Forbidden)</h2>
        <p className="text-sm text-slate-500 mt-2">
          Раздел «Аналитика OLAP» (Ф7) доступен только управляющему магазином и администратору.
        </p>
      </div>
    );
  }

  const chartData = quarterly.map((q) => ({
    label: q.label,
    revenue: Number(q.revenue),
    picked_qty: q.picked_qty,
  }));
  const maxQuarterRev = Math.max(...chartData.map((d) => d.revenue), 1);
  const maxCatRev = Math.max(...topCategories.map((c) => Number(c.revenue)), 1);

  return (
    <div className="space-y-5">
      {/* Header matching LR8 Fig 8 */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-slate-900">Аналитика выполнения заказов (Витрина данных OLAP)</h1>
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
            className="px-3 py-2 bg-white border border-slate-200 rounded-lg text-sm font-semibold text-slate-700"
          >
            <option value={2026}>2026 год</option>
            <option value={2025}>2025 год</option>
          </select>
          <button
            type="button"
            onClick={handleRunEtl}
            disabled={runningEtl}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] disabled:opacity-60 text-white text-sm font-semibold"
          >
            <Database className="w-4 h-4" /> {runningEtl ? 'Загрузка ETL...' : 'Обновить витрину (ETL)'}
          </button>
          <a
            href={`/api/analytics/export.xlsx?year=${year}`}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#10B981] hover:bg-[#059669] text-white text-sm font-semibold shadow-sm"
          >
            <Download className="w-4 h-4" /> Экспорт в Excel (.xlsx)
          </a>
        </div>
      </div>

      {toast && (
        <div
          className={`px-4 py-3 rounded-xl text-sm font-medium border ${
            toast.type === 'ok'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          {toast.text}
        </div>
      )}

      {/* 4 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Выручка за {year} г.</div>
          <div className="text-2xl font-extrabold text-slate-900 mt-1.5">
            {summary ? formatMoney(summary.year_revenue) : '—'}
          </div>
          {summary?.yoy_growth_pct !== null && summary?.yoy_growth_pct !== undefined && (
            <div
              className={`text-xs font-bold mt-1 ${
                summary.yoy_growth_pct >= 0 ? 'text-emerald-600' : 'text-rose-600'
              }`}
            >
              {summary.yoy_growth_pct >= 0 ? '+' : ''}
              {summary.yoy_growth_pct}% к {year - 1} г.
            </div>
          )}
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Собрано товаров</div>
          <div className="text-2xl font-extrabold text-slate-900 mt-1.5">
            {summary ? `${summary.picked_qty_year} шт.` : '—'}
          </div>
          <div className="text-xs font-semibold text-[#0073E6] mt-1">
            {summary ? `${summary.items_count_year} поз. в витрине` : ''}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Ср. время сборки</div>
          <div className="text-2xl font-extrabold text-slate-900 mt-1.5">
            {summary ? `${summary.avg_picking_minutes.toFixed(1)} мин.` : '—'}
          </div>
          <div className="text-xs font-semibold text-emerald-600 mt-1">норма ≤ 35 мин.</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Итого (все годы в DWH)</div>
          <div className="text-2xl font-extrabold text-slate-900 mt-1.5">
            {summary ? formatMoney(summary.total_revenue_all) : '—'}
          </div>
          <div className="text-xs font-semibold text-[#0073E6] mt-1">
            {summary ? `выдано ${summary.issued_orders_all} · отмен ${summary.cancelled_orders_all}` : ''}
          </div>
        </div>
      </div>

      {/* Charts Row: Quarterly BarChart + Top-5 Categories */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <h2 className="text-sm font-bold text-slate-900 mb-4">Динамика выручки по кварталам {year} г.</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 10, right: 16, left: 4, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="label" tick={{ fill: '#64748B', fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis
                  tick={{ fill: '#64748B', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v: number) => `${Math.round(v / 1000)}k`}
                />
                <Tooltip
                  formatter={(value: number) => [formatMoney(value), 'Выручка']}
                  contentStyle={{ borderRadius: 10, borderColor: '#E2E8F0', fontSize: 12 }}
                />
                <Bar dataKey="revenue" radius={[8, 8, 0, 0]} maxBarSize={68}>
                  {chartData.map((entry, idx) => (
                    <Cell
                      key={`bar-${idx}`}
                      fill={entry.revenue >= maxQuarterRev * 0.99 ? '#1D6FF2' : '#7CB9F9'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <h2 className="text-sm font-bold text-slate-900 mb-4">Топ-5 разделов каталога ({year} г.)</h2>
          {topCategories.length === 0 ? (
            <div className="py-16 text-center text-xs text-slate-400">
              Нет данных за {year} г. Нажмите «Обновить витрину (ETL)».
            </div>
          ) : (
            <div className="space-y-4">
              {topCategories.map((cat) => {
                const pct = Math.max(6, Math.round((Number(cat.revenue) / maxCatRev) * 100));
                return (
                  <div key={cat.category_name} className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-slate-700">{cat.category_name}</span>
                      <span className="font-bold text-slate-900">
                        {formatMoney(cat.revenue)}{' '}
                        <span className="font-normal text-slate-400">({cat.picked_qty} шт.)</span>
                      </span>
                    </div>
                    <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full bg-[#1D6FF2] transition-all duration-500"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Expiring <24h Registry (Output Form В3) */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-bold text-slate-900">
            Реестр заказов с истекающим сроком хранения (&lt;24 ч) — Форма В3
          </h2>
          <span className="text-xs font-semibold text-amber-700 bg-amber-50 px-2.5 py-1 rounded-full">
            Всего: {expiring.length}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-50/70 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                <th className="py-3 px-5">№ заказа</th>
                <th className="py-3 px-4">Магазин</th>
                <th className="py-3 px-4">Покупатель</th>
                <th className="py-3 px-4">Телефон</th>
                <th className="py-3 px-4 text-right">Сумма</th>
                <th className="py-3 px-4">Хранение до</th>
                <th className="py-3 px-4 text-center">Продлён</th>
                <th className="py-3 px-5 text-center">Статус</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {expiring.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-xs text-slate-400">
                    Заказов с истекающим сроком хранения менее 24 часов нет
                  </td>
                </tr>
              ) : (
                expiring.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-5 font-mono font-bold text-slate-900">{item.order_number}</td>
                    <td className="py-3 px-4 text-xs text-slate-600">{item.store_code}</td>
                    <td className="py-3 px-4 text-xs font-medium text-slate-800">{item.customer_name}</td>
                    <td className="py-3 px-4 text-xs text-slate-500">{item.customer_phone}</td>
                    <td className="py-3 px-4 text-right font-bold text-slate-900">{formatMoney(item.total_amount)}</td>
                    <td className="py-3 px-4 text-xs text-slate-600">{formatDateTime(item.storage_expires_at)}</td>
                    <td className="py-3 px-4 text-center text-xs">{item.is_extended ? 'Да' : 'Нет'}</td>
                    <td className="py-3 px-5 text-center">
                      <StorageBadge badge={item.storage_badge} />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
