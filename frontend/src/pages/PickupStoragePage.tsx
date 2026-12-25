import { useCallback, useEffect, useState } from 'react';
import { Clock, CreditCard, PackageCheck, Search, ShieldAlert } from 'lucide-react';
import { api, ApiError, formatDateTime, formatMoney } from '../api/client';
import { IssueOrderModal } from '../components/IssueOrderModal';
import { PAYMENT_STATUS_META, StorageBadge } from '../components/StatusBadge';
import type { PickupDashboard, PickupOrderItem } from '../types';

export function PickupStoragePage() {
  const [data, setData] = useState<PickupDashboard | null>(null);
  const [search, setSearch] = useState('');
  const [forbidden, setForbidden] = useState(false);
  const [modalOrder, setModalOrder] = useState<PickupOrderItem | null | undefined>(undefined);
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const showMsg = (type: 'ok' | 'err', text: string) => {
    setToast({ type, text });
    window.setTimeout(() => setToast(null), 5000);
  };

  const loadData = useCallback(async () => {
    try {
      const res = await api.getPickupDashboard(search.trim() || undefined);
      setData(res);
      setForbidden(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setForbidden(true);
      } else {
        showMsg('err', err instanceof Error ? err.message : 'Ошибка загрузки реестра выдачи');
      }
    }
  }, [search]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleExtend = async (order: PickupOrderItem) => {
    setBusyId(order.id);
    try {
      await api.extendStorage(order.id);
      await loadData();
      showMsg('ok', `Срок хранения заказа ${order.order_number} продлён на +24 часа.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка продления');
    } finally {
      setBusyId(null);
    }
  };

  const handleCancel = async (order: PickupOrderItem) => {
    if (!window.confirm(`Отменить заказ ${order.order_number} и снять складской резерв?`)) return;
    setBusyId(order.id);
    try {
      await api.cancelOrder(order.id, 'Отмена невостребованного/просроченного заказа в ПВЗ');
      await loadData();
      showMsg('ok', `Заказ ${order.order_number} отменён, резерв переведён в 'released', уведомление отправлено.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка отмены заказа');
    } finally {
      setBusyId(null);
    }
  };

  const handleConfirmPosPayment = async (order: PickupOrderItem) => {
    setBusyId(order.id);
    try {
      await api.confirmPayment(order.id);
      await loadData();
      showMsg('ok', `Оплата заказа ${order.order_number} подтверждена на кассе.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка подтверждения оплаты');
    } finally {
      setBusyId(null);
    }
  };

  const handleCheckExpired = async () => {
    try {
      const res = await api.checkExpiredOrders();
      await loadData();
      showMsg(
        'ok',
        res.cancelled_count > 0
          ? `Регламентная проверка: отменено просроченных заказов — ${res.cancelled_count} (${res.cancelled_orders.join(', ')}).`
          : 'Просроченных заказов для отмены не обнаружено.',
      );
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка проверки просрочки');
    }
  };

  if (forbidden) {
    return (
      <div className="bg-white border border-rose-200 rounded-2xl p-10 text-center max-w-lg mx-auto mt-12 shadow-sm">
        <ShieldAlert className="w-12 h-12 text-rose-500 mx-auto mb-3" />
        <h2 className="text-lg font-bold text-slate-900">Доступ ограничен (HTTP 403 Forbidden)</h2>
        <p className="text-sm text-slate-500 mt-2">
          Раздел «Выдача и хранение» (Ф5–Ф6) доступен только ролям «Управляющий магазином» и «Администратор».
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Header matching LR8 Fig 5 */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-slate-900">Выдача заказов и контроль сроков хранения</h1>
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Поиск: № заказа или код выдачи..."
              className="pl-9 pr-3.5 py-2 w-64 bg-white border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0073E6]"
            />
          </div>
          <button
            type="button"
            onClick={handleCheckExpired}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-sm font-semibold"
          >
            <Clock className="w-4 h-4" /> Отменить просроченные
          </button>
          <button
            type="button"
            onClick={() => setModalOrder(null)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-sm font-semibold shadow-sm"
          >
            <PackageCheck className="w-4 h-4" /> Оформить выдачу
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

      {/* 3 KPI Counters */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Готовы к выдаче</div>
          <div className="text-3xl font-extrabold text-slate-900 mt-1.5">{data?.ready_count ?? 0}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Истекают за 24 часа</div>
          <div className="text-3xl font-extrabold text-amber-600 mt-1.5">{data?.expiring_24h_count ?? 0}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Выдано сегодня</div>
          <div className="text-3xl font-extrabold text-emerald-600 mt-1.5">{data?.issued_today_count ?? 0}</div>
        </div>
      </div>

      {/* Pickup Table */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-50/80 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                <th className="py-3.5 px-5">№ заказа</th>
                <th className="py-3.5 px-4">Покупатель</th>
                <th className="py-3.5 px-4">Код выдачи</th>
                <th className="py-3.5 px-4">Оплата / Сумма</th>
                <th className="py-3.5 px-4">Хранение до</th>
                <th className="py-3.5 px-4 text-center">Статус</th>
                <th className="py-3.5 px-5 text-right">Действие</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!data || data.orders.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-400">
                    Заказы на хранении не найдены
                  </td>
                </tr>
              ) : (
                data.orders.map((ord) => {
                  const payMeta = PAYMENT_STATUS_META[ord.payment_status];
                  return (
                    <tr key={ord.id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3.5 px-5">
                        <div className="font-bold font-mono text-slate-900">{ord.order_number}</div>
                        <div className="text-[11px] text-slate-400">{ord.store_code}</div>
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="font-medium text-slate-800">{ord.customer_name}</div>
                        <div className="text-xs text-slate-400">{ord.customer_phone}</div>
                      </td>
                      <td className="py-3.5 px-4 font-mono font-semibold text-slate-700">{ord.pickup_code}</td>
                      <td className="py-3.5 px-4">
                        <div className="font-bold text-slate-900">{formatMoney(ord.total_amount)}</div>
                        <span className={`inline-block mt-0.5 px-2 py-0.5 rounded text-[10px] font-semibold ${payMeta.cls}`}>
                          {payMeta.label}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-xs text-slate-600">
                        <div>{formatDateTime(ord.storage_expires_at)}</div>
                        {ord.is_extended && (
                          <span className="text-[10px] font-semibold text-sky-700">Продлён +24ч</span>
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        <StorageBadge badge={ord.storage_badge} />
                      </td>
                      <td className="py-3.5 px-5 text-right whitespace-nowrap space-x-2">
                        {ord.payment_status !== 'paid' && ord.storage_badge !== 'Просрочен' && (
                          <button
                            type="button"
                            onClick={() => handleConfirmPosPayment(ord)}
                            disabled={busyId === ord.id}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-amber-100 hover:bg-amber-200 text-amber-900 text-xs font-semibold"
                          >
                            <CreditCard className="w-3 h-3" /> Оплата
                          </button>
                        )}
                        {ord.status === 'ready_for_pickup' && (
                          <button
                            type="button"
                            onClick={() => setModalOrder(ord)}
                            className="text-xs font-bold text-[#0073E6] hover:underline"
                          >
                            Выдать
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleExtend(ord)}
                          disabled={ord.is_extended || busyId === ord.id}
                          title={ord.is_extended ? 'Повторное продление запрещено (HTTP 409)' : 'Продлить на 24 часа'}
                          className={`text-xs font-bold ${
                            ord.is_extended
                              ? 'text-slate-300 cursor-not-allowed'
                              : 'text-amber-600 hover:underline'
                          }`}
                        >
                          Продлить +24ч
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCancel(ord)}
                          disabled={busyId === ord.id}
                          className="text-xs font-bold text-rose-600 hover:underline"
                        >
                          Отменить
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {modalOrder !== undefined && (
        <IssueOrderModal
          initialOrder={modalOrder}
          onClose={() => setModalOrder(undefined)}
          onIssued={() => {
            loadData();
          }}
        />
      )}
    </div>
  );
}
