import { useCallback, useEffect, useState } from 'react';
import { Bell, CheckCircle2, RefreshCw } from 'lucide-react';
import { api, formatDateTime } from '../api/client';
import { ISSUE_TYPE_LABELS, NOTIF_STATUS_META, NOTIF_TYPE_LABELS } from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';
import type { IssueType, NotificationItem, OrderIssue } from '../types';

export function IssuesNotificationsPage() {
  const { employee } = useAuth();
  const canResolve =
    employee?.role === 'admin' || employee?.role === 'store_manager' || employee?.role === 'stock_specialist';
  const isManagerOrAdmin = employee?.role === 'admin' || employee?.role === 'store_manager';

  const [issues, setIssues] = useState<OrderIssue[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [resolvedFilter, setResolvedFilter] = useState<'all' | 'open' | 'resolved'>('all');
  const [typeFilter, setTypeFilter] = useState<'' | IssueType>('');
  const [activeTab, setActiveTab] = useState<'issues' | 'notifications'>('issues');
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const showMsg = (type: 'ok' | 'err', text: string) => {
    setToast({ type, text });
    window.setTimeout(() => setToast(null), 4000);
  };

  const loadAll = useCallback(async () => {
    const [iss, notifs] = await Promise.all([
      api.getIssues({
        is_resolved: resolvedFilter === 'all' ? undefined : resolvedFilter === 'resolved',
        issue_type: typeFilter || undefined,
      }),
      api.getNotifications(),
    ]);
    setIssues(iss);
    setNotifications(notifs);
  }, [resolvedFilter, typeFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleResolve = async (issue: OrderIssue, retryReserve: boolean) => {
    try {
      await api.resolveIssue(issue.id, retryReserve);
      await loadAll();
      showMsg(
        'ok',
        retryReserve
          ? `Проблема по заказу ${issue.order_number} закрыта, выполнен повторный запрос резерва WMS.`
          : `Проблема по заказу ${issue.order_number} отмечена как решённая.`,
      );
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка обработки проблемы');
    }
  };

  const handleDispatch = async () => {
    try {
      const res = await api.dispatchNotifications();
      await loadAll();
      showMsg('ok', `Отправлено запланированных уведомлений: ${res.dispatched_count}.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка отправки уведомлений');
    }
  };

  const openIssuesCount = issues.filter((i) => !i.is_resolved).length;
  const failedNotifCount = notifications.filter((n) => n.status === 'failed').length;

  return (
    <div className="space-y-5">
      {/* Header matching LR8 Fig 7 */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-slate-900">Проблемные заказы и журнал уведомлений</h1>
        <div className="flex items-center gap-2.5">
          {isManagerOrAdmin && (
            <button
              type="button"
              onClick={handleDispatch}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-sm font-semibold shadow-sm"
            >
              <Bell className="w-4 h-4" /> Отправить плановые уведомления
            </button>
          )}
          <button
            type="button"
            onClick={() => loadAll()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-sm font-semibold"
          >
            <RefreshCw className="w-4 h-4" /> Обновить
          </button>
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

      {/* 3 KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Требуют решения</div>
          <div className="text-3xl font-extrabold text-rose-600 mt-1.5">{openIssuesCount}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Уведомлений в журнале</div>
          <div className="text-3xl font-extrabold text-slate-900 mt-1.5">{notifications.length}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Ошибок доставки</div>
          <div className="text-3xl font-extrabold text-amber-600 mt-1.5">{failedNotifCount}</div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200">
        <button
          type="button"
          onClick={() => setActiveTab('issues')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors ${
            activeTab === 'issues'
              ? 'border-[#0073E6] text-[#0073E6]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          Журнал проблем сборки (order_issues · {issues.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('notifications')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors ${
            activeTab === 'notifications'
              ? 'border-[#0073E6] text-[#0073E6]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          Журнал уведомлений покупателям (notifications · {notifications.length})
        </button>
      </div>

      {activeTab === 'issues' ? (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex flex-wrap items-center gap-3">
            <select
              value={resolvedFilter}
              onChange={(e) => setResolvedFilter(e.target.value as 'all' | 'open' | 'resolved')}
              className="px-3 py-1.5 border border-slate-200 rounded-lg text-xs font-medium"
            >
              <option value="all">Все статусы</option>
              <option value="open">Только открытые</option>
              <option value="resolved">Только решённые</option>
            </select>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value as '' | IssueType)}
              className="px-3 py-1.5 border border-slate-200 rounded-lg text-xs font-medium"
            >
              <option value="">Все типы проблем</option>
              {(Object.keys(ISSUE_TYPE_LABELS) as IssueType[]).map((k) => (
                <option key={k} value={k}>
                  {ISSUE_TYPE_LABELS[k]}
                </option>
              ))}
            </select>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50/80 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                  <th className="py-3 px-5">№ заказа</th>
                  <th className="py-3 px-4">Тип проблемы</th>
                  <th className="py-3 px-4">Описание</th>
                  <th className="py-3 px-4">Сотрудник / Время</th>
                  <th className="py-3 px-4 text-center">Статус</th>
                  {canResolve && <th className="py-3 px-5 text-right">Действие</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {issues.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-slate-400">
                      Записей по выбранному фильтру нет
                    </td>
                  </tr>
                ) : (
                  issues.map((iss) => (
                    <tr key={iss.id} className="hover:bg-slate-50/70">
                      <td className="py-3.5 px-5 font-mono font-bold text-slate-900 whitespace-nowrap">
                        {iss.order_number}
                      </td>
                      <td className="py-3.5 px-4 text-xs font-semibold text-slate-700 whitespace-nowrap">
                        {ISSUE_TYPE_LABELS[iss.issue_type]}
                      </td>
                      <td className="py-3.5 px-4 text-xs text-slate-600 max-w-md">{iss.description}</td>
                      <td className="py-3.5 px-4 text-xs text-slate-500 whitespace-nowrap">
                        <div>{iss.reporter_name}</div>
                        <div className="text-[11px] text-slate-400">{formatDateTime(iss.created_at)}</div>
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        <span
                          className={`inline-block min-w-[82px] px-2.5 py-1 rounded-md text-xs font-semibold ${
                            iss.is_resolved ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                          }`}
                        >
                          {iss.is_resolved ? 'Решена' : 'Открыта'}
                        </span>
                      </td>
                      {canResolve && (
                        <td className="py-3.5 px-5 text-right whitespace-nowrap space-x-2">
                          {!iss.is_resolved && (
                            <>
                              <button
                                type="button"
                                onClick={() => handleResolve(iss, false)}
                                className="inline-flex items-center gap-1 text-xs font-bold text-emerald-700 hover:underline"
                              >
                                <CheckCircle2 className="w-3.5 h-3.5" /> Решить
                              </button>
                              {iss.issue_type === 'reserve_failed' && (
                                <button
                                  type="button"
                                  onClick={() => handleResolve(iss, true)}
                                  className="text-xs font-bold text-[#0073E6] hover:underline"
                                >
                                  Повторить резерв
                                </button>
                              )}
                            </>
                          )}
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50/80 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                  <th className="py-3 px-5">№ заказа</th>
                  <th className="py-3 px-4">Покупатель / Телефон</th>
                  <th className="py-3 px-4">Тип уведомления</th>
                  <th className="py-3 px-4">Запланировано</th>
                  <th className="py-3 px-4">Отправлено</th>
                  <th className="py-3 px-5 text-center">Статус</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {notifications.map((n) => {
                  const meta = NOTIF_STATUS_META[n.status];
                  return (
                    <tr key={n.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-5 font-mono font-bold text-slate-900">{n.order_number}</td>
                      <td className="py-3 px-4 text-xs">
                        <div className="font-medium text-slate-800">{n.customer_name}</div>
                        <div className="text-slate-400">{n.customer_phone}</div>
                      </td>
                      <td className="py-3 px-4 text-xs font-medium text-slate-700">
                        {NOTIF_TYPE_LABELS[n.notification_type] || n.notification_type}
                      </td>
                      <td className="py-3 px-4 text-xs text-slate-500">{formatDateTime(n.planned_at)}</td>
                      <td className="py-3 px-4 text-xs text-slate-500">{formatDateTime(n.sent_at)}</td>
                      <td className="py-3 px-5 text-center">
                        <span className={`inline-block px-2.5 py-1 rounded-md text-xs font-semibold ${meta.cls}`}>
                          {meta.label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
