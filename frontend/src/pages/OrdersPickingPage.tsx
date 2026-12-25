import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  Plus,
  Printer,
  RefreshCw,
  ScanBarcode,
  Search,
  Trash2,
  UserCheck,
} from 'lucide-react';
import { api, formatDateTime, formatMoney } from '../api/client';
import { CreateOrderModal } from '../components/CreateOrderModal';
import { IssueModal } from '../components/IssueModal';
import { OrderStepper } from '../components/OrderStepper';
import { ISSUE_TYPE_LABELS, ORDER_STATUS_META, OrderStatusBadge } from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';
import type { Employee, IssueType, OrderDetail, OrderStatus, OrderSummary } from '../types';

const STATUS_FILTERS: { value: '' | OrderStatus; label: string }[] = [
  { value: '', label: 'Все' },
  { value: 'awaiting_picking', label: 'Ожидают сборки' },
  { value: 'picking', label: 'В сборке' },
  { value: 'requires_decision', label: 'Требуют решения' },
  { value: 'ready_for_pickup', label: 'Готовы' },
  { value: 'issued', label: 'Выданы' },
];

export function OrdersPickingPage() {
  const { employee } = useAuth();
  const isManagerOrAdmin = employee?.role === 'admin' || employee?.role === 'store_manager';

  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const [storePickers, setStorePickers] = useState<Employee[]>([]);
  const [chosenPickerId, setChosenPickerId] = useState<number | ''>('');

  const [statusFilter, setStatusFilter] = useState<'' | OrderStatus>('');
  const [search, setSearch] = useState('');
  const [scanSku, setScanSku] = useState('');
  const [pickedDrafts, setPickedDrafts] = useState<Record<number, string>>({});
  const [itemErrors, setItemErrors] = useState<Record<number, string>>({});

  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [showIssueModal, setShowIssueModal] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);

  const showMsg = (type: 'ok' | 'err', text: string) => {
    setToast({ type, text });
    window.setTimeout(() => setToast(null), 4500);
  };

  const fetchOrders = useCallback(async () => {
    try {
      const list = await api.getOrders({
        status: statusFilter || undefined,
        search: search.trim() || undefined,
      });
      setOrders(list);
      setSelectedId((prev) => {
        if (prev && list.some((o) => o.id === prev)) return prev;
        const preferred = list.find((o) => o.order_number === 'DM-2026-4812') || list.find((o) => o.status === 'picking') || list[0];
        return preferred ? preferred.id : null;
      });
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка загрузки заказов');
    }
  }, [statusFilter, search]);

  const fetchDetail = useCallback(async (id: number) => {
    try {
      const d = await api.getOrder(id);
      setDetail(d);
      setChosenPickerId(d.picker_id ?? '');
      const drafts: Record<number, string> = {};
      d.items.forEach((it) => {
        drafts[it.id] = String(it.picked_quantity);
      });
      setPickedDrafts(drafts);
      setItemErrors({});

      const emps = await api.getEmployees({ store_id: d.store_id });
      setStorePickers(emps);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка загрузки карточки заказа');
    }
  }, []);

  useEffect(() => {
    fetchOrders();
  }, [fetchOrders]);

  useEffect(() => {
    if (selectedId !== null) {
      fetchDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, fetchDetail]);

  const handleAssignPicker = async () => {
    if (!detail || !chosenPickerId) return;
    setBusy(true);
    try {
      const updated = await api.assignPicker(detail.id, Number(chosenPickerId));
      setDetail(updated);
      await fetchOrders();
      showMsg('ok', `Сборщик назначен. Заказ ${updated.order_number} переведён в сборку.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка назначения сборщика');
    } finally {
      setBusy(false);
    }
  };

  const handlePickChange = async (itemId: number, rawVal: string, maxQty: number) => {
    setPickedDrafts((prev) => ({ ...prev, [itemId]: rawVal }));
    const parsed = Number(rawVal);
    if (rawVal.trim() === '' || !Number.isInteger(parsed) || parsed < 0 || parsed > maxQty) {
      setItemErrors((prev) => ({
        ...prev,
        [itemId]: `Допустимо целое от 0 до ${maxQty}`,
      }));
      return;
    }
    setItemErrors((prev) => {
      const next = { ...prev };
      delete next[itemId];
      return next;
    });
    if (!detail) return;
    try {
      const updated = await api.pickItem(detail.id, itemId, parsed);
      setDetail(updated);
      await fetchOrders();
    } catch (err) {
      setItemErrors((prev) => ({
        ...prev,
        [itemId]: err instanceof Error ? err.message : 'Ошибка сохранения',
      }));
    }
  };

  const handleScanSku = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !scanSku.trim()) return;
    const item = detail.items.find((i) => i.product?.sku.toLowerCase() === scanSku.trim().toLowerCase());
    if (!item) {
      showMsg('err', `Артикул ${scanSku.trim()} отсутствует в составе заказа ${detail.order_number}`);
      return;
    }
    const nextQty = Math.min(item.quantity, item.picked_quantity + 1);
    setBusy(true);
    try {
      const updated = await api.scanPickSku(detail.id, scanSku.trim(), nextQty);
      setDetail(updated);
      setPickedDrafts((prev) => ({ ...prev, [item.id]: String(nextQty) }));
      setScanSku('');
      await fetchOrders();
      showMsg('ok', `Отсканирован ${item.product?.sku}: собрано ${nextQty} из ${item.quantity} шт.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка сканирования SKU');
    } finally {
      setBusy(false);
    }
  };

  const handleCompletePicking = async () => {
    if (!detail) return;
    setBusy(true);
    try {
      const updated = await api.completePicking(detail.id);
      setDetail(updated);
      await fetchOrders();
      showMsg('ok', `Сборка заказа ${updated.order_number} подтверждена! Уведомление с кодом ${updated.pickup_code} отправлено.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Не удалось подтвердить сборку');
    } finally {
      setBusy(false);
    }
  };

  const handleRetryReserve = async () => {
    if (!detail) return;
    setBusy(true);
    try {
      const updated = await api.reserveOrder(detail.id);
      setDetail(updated);
      await fetchOrders();
      if (updated.status === 'awaiting_picking') {
        showMsg('ok', 'Полный резерв в WMS успешно подтверждён!');
      } else {
        showMsg('err', 'Отказ полного резерва в WMS: остатков по-прежнему недостаточно.');
      }
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка запроса резерва');
    } finally {
      setBusy(false);
    }
  };

  const handleReportIssue = async (issueType: IssueType, description: string) => {
    if (!detail) return;
    const updated = await api.reportIssue(detail.id, issueType, description);
    setDetail(updated);
    await fetchOrders();
    showMsg('ok', `Проблема зафиксирована. Заказ ${updated.order_number} переведён в «Требует решения».`);
  };

  const handleDeleteOrder = async () => {
    if (!detail || !window.confirm(`Удалить заказ ${detail.order_number}?`)) return;
    setBusy(true);
    try {
      await api.deleteOrder(detail.id);
      setSelectedId(null);
      await fetchOrders();
      showMsg('ok', `Заказ ${detail.order_number} удалён.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Нет прав на удаление');
    } finally {
      setBusy(false);
    }
  };

  const allItemsPicked = Boolean(detail && detail.items.length > 0 && detail.items.every((i) => i.is_picked));
  const hasUnresolvedIssues = Boolean(detail && detail.issues.some((i) => !i.is_resolved));
  const canCompletePicking = Boolean(detail && detail.status === 'picking' && allItemsPicked && !hasUnresolvedIssues);

  const minutesInWork = detail
    ? Math.max(
        1,
        Math.round(
          ((detail.ready_at ? new Date(detail.ready_at).getTime() : Date.now()) -
            new Date(detail.created_at).getTime()) /
            60000,
        ),
      )
    : 0;

  return (
    <div className="space-y-4">
      {toast && (
        <div
          className={`px-4 py-3 rounded-xl text-sm font-medium border shadow-sm ${
            toast.type === 'ok'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          {toast.text}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Left Queue Panel */}
        <div className="xl:col-span-4 bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Очередь заказов ({orders.length})</h2>
              <button
                type="button"
                onClick={() => setShowCreateModal(true)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-xs font-semibold transition-colors"
              >
                <Plus className="w-3.5 h-3.5" /> Новый заказ
              </button>
            </div>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Поиск № заказа, покупателя, кода..."
                className="w-full pl-9 pr-3 py-2 border border-slate-200 rounded-lg text-xs focus:outline-none focus:ring-2 focus:ring-[#0073E6]"
              />
            </div>
            <div className="flex flex-wrap gap-1.5">
              {STATUS_FILTERS.map((f) => (
                <button
                  key={f.value}
                  type="button"
                  onClick={() => setStatusFilter(f.value)}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-colors ${
                    statusFilter === f.value
                      ? 'bg-[#0073E6] text-white'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          <div className="divide-y divide-slate-100 max-h-[680px] overflow-y-auto">
            {orders.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-400">Заказы не найдены</div>
            ) : (
              orders.map((o) => {
                const active = o.id === selectedId;
                return (
                  <button
                    key={o.id}
                    type="button"
                    onClick={() => setSelectedId(o.id)}
                    className={`w-full text-left p-3.5 transition-colors ${
                      active ? 'bg-blue-50/80 border-l-4 border-[#0073E6]' : 'hover:bg-slate-50 border-l-4 border-transparent'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-sm text-slate-900 font-mono">{o.order_number}</span>
                      <OrderStatusBadge status={o.status} />
                    </div>
                    <div className="mt-1 flex items-center justify-between text-xs text-slate-500">
                      <span className="truncate">{o.customer_name}</span>
                      <span className="font-semibold text-slate-800 shrink-0">{formatMoney(o.total_amount)}</span>
                    </div>
                    <div className="mt-1 flex items-center justify-between text-[11px] text-slate-400">
                      <span>
                        {o.store_code} · Поз.: {o.picked_items_count}/{o.items_count}
                      </span>
                      <span>{o.picker_name ? o.picker_name.split(' ')[0] : 'Без сборщика'}</span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Right Order Detail Card (matches LR8 Fig 4) */}
        <div className="xl:col-span-8 space-y-4">
          {!detail ? (
            <div className="bg-white border border-slate-200 rounded-xl p-12 text-center text-slate-400">
              Выберите заказ из очереди слева для просмотра и комплектации
            </div>
          ) : (
            <>
              {/* Top Breadcrumb + Action Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h1 className="text-lg font-bold text-slate-900">
                    Заказы <span className="text-slate-400 font-normal mx-1">/</span> Заказ № {detail.order_number}{' '}
                    <span className="text-sm font-medium text-slate-500">
                      (Магазин {detail.store.store_code}, {detail.store.city})
                    </span>
                  </h1>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {detail.status === 'requires_decision' && (
                    <button
                      type="button"
                      onClick={handleRetryReserve}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-xs font-semibold"
                    >
                      <RefreshCw className="w-3.5 h-3.5" /> Повторить резерв WMS
                    </button>
                  )}
                  {detail.status === 'issued' && isManagerOrAdmin && (
                    <a
                      href={`/api/orders/${detail.id}/receipt`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-xs font-semibold"
                    >
                      <Printer className="w-3.5 h-3.5" /> Талон выдачи
                    </a>
                  )}
                  {detail.status !== 'issued' && detail.status !== 'cancelled' && (
                    <button
                      type="button"
                      onClick={() => setShowIssueModal(true)}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-rose-50 hover:border-rose-300 hover:text-rose-700 text-slate-700 text-xs font-semibold transition-colors"
                    >
                      <AlertTriangle className="w-3.5 h-3.5" /> Проблема
                    </button>
                  )}
                  {detail.status === 'picking' && (
                    <button
                      type="button"
                      onClick={handleCompletePicking}
                      disabled={!canCompletePicking || busy}
                      title={
                        !allItemsPicked
                          ? 'Соберите 100% позиций для подтверждения сборки'
                          : hasUnresolvedIssues
                            ? 'Есть нерешённые проблемы'
                            : 'Перевести в статус Готов к выдаче'
                      }
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#10B981] hover:bg-[#059669] disabled:bg-slate-300 disabled:cursor-not-allowed text-white text-xs font-semibold shadow-sm transition-colors"
                    >
                      <CheckCircle2 className="w-4 h-4" /> Подтвердить сборку
                    </button>
                  )}
                  {isManagerOrAdmin && (
                    <button
                      type="button"
                      onClick={handleDeleteOrder}
                      title="Удалить заказ"
                      className="p-2 rounded-lg border border-slate-200 text-slate-400 hover:text-rose-600 hover:border-rose-200 bg-white"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>

              {/* 4-Step Horizontal Stepper */}
              <OrderStepper status={detail.status} />

              {/* Body: 2 Columns */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <div className="lg:col-span-2 space-y-4">
                  {/* Customer & Picker Card */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
                    <h3 className="text-sm font-bold text-slate-900 mb-3.5">Данные заказа и покупателя</h3>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                      <div>
                        <label className="block text-[11px] font-medium text-slate-400 mb-1">Покупатель</label>
                        <div className="px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-800 font-medium">
                          {detail.customer.full_name}
                        </div>
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-slate-400 mb-1">Телефон</label>
                        <div className="px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-800">
                          {detail.customer.phone}
                        </div>
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-slate-400 mb-1">Оплата</label>
                        <div className="px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-800">
                          {detail.payment_method === 'prepaid' ? 'Онлайн' : 'При получении'} (
                          {detail.payment_status === 'paid'
                            ? 'оплачен'
                            : detail.payment_status === 'refunded'
                              ? 'возврат'
                              : 'ожидает оплаты'}
                          )
                        </div>
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-slate-400 mb-1">Сборщик (Ф2)</label>
                        {detail.status === 'awaiting_picking' || detail.status === 'picking' ? (
                          <div className="flex gap-1.5">
                            <select
                              value={chosenPickerId}
                              onChange={(e) => setChosenPickerId(e.target.value ? Number(e.target.value) : '')}
                              className="flex-1 min-w-0 px-2.5 py-2 rounded-lg bg-white border border-slate-300 text-xs text-slate-800"
                            >
                              <option value="">Выберите сотрудника...</option>
                              {storePickers.map((p) => (
                                <option key={p.id} value={p.id}>
                                  {p.full_name}
                                </option>
                              ))}
                            </select>
                            <button
                              type="button"
                              onClick={handleAssignPicker}
                              disabled={!chosenPickerId || busy}
                              className="inline-flex items-center gap-1 px-2.5 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] disabled:bg-slate-300 text-white text-xs font-semibold shrink-0"
                            >
                              <UserCheck className="w-3.5 h-3.5" /> Назначить
                            </button>
                          </div>
                        ) : (
                          <div className="px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-800">
                            {detail.picker ? detail.picker.full_name : 'Не назначен'}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Order Items / Picking Table */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-sm font-bold text-slate-900">Состав заказа (отметка комплектации)</h3>
                      {detail.status === 'picking' && (
                        <form onSubmit={handleScanSku} className="flex items-center gap-1.5">
                          <div className="relative">
                            <ScanBarcode className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
                            <input
                              type="text"
                              value={scanSku}
                              onChange={(e) => setScanSku(e.target.value)}
                              placeholder="Сканировать SKU..."
                              className="pl-8 pr-2.5 py-1.5 border border-slate-300 rounded-lg text-xs w-44 font-mono focus:ring-2 focus:ring-[#0073E6]"
                            />
                          </div>
                          <button
                            type="submit"
                            className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold"
                          >
                            +1
                          </button>
                        </form>
                      )}
                    </div>

                    <div className="overflow-x-auto">
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="text-left text-xs text-slate-400 border-b border-slate-200">
                            <th className="pb-2.5 font-medium">SKU / Товар</th>
                            <th className="pb-2.5 font-medium text-center">Заказано</th>
                            <th className="pb-2.5 font-medium text-center">Собрано</th>
                            <th className="pb-2.5 font-medium text-right">Сумма</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {detail.items.map((item) => {
                            const errMsg = itemErrors[item.id];
                            const lineSum = Number(item.unit_price) * item.quantity;
                            return (
                              <tr key={item.id}>
                                <td className="py-3 pr-3">
                                  <div className="font-mono text-xs text-slate-500">{item.product?.sku}</div>
                                  <div className="text-slate-900 font-medium text-xs sm:text-sm">
                                    {item.product?.name}
                                  </div>
                                </td>
                                <td className="py-3 text-center text-xs font-medium text-slate-700 whitespace-nowrap">
                                  {item.quantity} шт.
                                </td>
                                <td className="py-3 text-center">
                                  {detail.status === 'picking' ? (
                                    <div className="inline-flex flex-col items-center">
                                      <div className="inline-flex items-center gap-1">
                                        <input
                                          type="number"
                                          min={0}
                                          max={item.quantity}
                                          value={pickedDrafts[item.id] ?? String(item.picked_quantity)}
                                          onChange={(e) => handlePickChange(item.id, e.target.value, item.quantity)}
                                          className={`w-16 px-2 py-1 text-center text-xs font-bold rounded-md border ${
                                            errMsg
                                              ? 'border-rose-500 bg-rose-50 text-rose-700'
                                              : item.is_picked
                                                ? 'border-emerald-300 bg-emerald-100 text-emerald-800'
                                                : 'border-slate-300 bg-white text-slate-800'
                                          }`}
                                        />
                                        {!item.is_picked && (
                                          <button
                                            type="button"
                                            onClick={() => handlePickChange(item.id, String(item.quantity), item.quantity)}
                                            title="Отметить полностью собранным"
                                            className="p-1 rounded-md bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200"
                                          >
                                            <Check className="w-3.5 h-3.5" />
                                          </button>
                                        )}
                                      </div>
                                      {errMsg && <span className="text-[10px] text-rose-600 mt-0.5">{errMsg}</span>}
                                    </div>
                                  ) : (
                                    <span
                                      className={`inline-block px-3 py-1 rounded-md text-xs font-semibold ${
                                        item.is_picked
                                          ? 'bg-emerald-100 text-emerald-800'
                                          : 'bg-slate-100 text-slate-600'
                                      }`}
                                    >
                                      {item.picked_quantity} шт.
                                    </span>
                                  )}
                                </td>
                                <td className="py-3 text-right font-bold text-slate-900 whitespace-nowrap text-xs sm:text-sm">
                                  {formatMoney(lineSum)}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>

                    {/* Reserve Banner */}
                    {detail.reservations.length > 0 && (
                      <div
                        className={`px-3.5 py-2.5 rounded-lg text-xs font-semibold ${
                          detail.reservations[0].status === 'failed'
                            ? 'bg-rose-50 text-rose-700 border border-rose-200'
                            : detail.reservations[0].status === 'released'
                              ? 'bg-slate-100 text-slate-600 border border-slate-200'
                              : 'bg-sky-50 text-[#0073E6] border border-sky-200/80'
                        }`}
                      >
                        {detail.reservations[0].status === 'failed'
                          ? `Отказ полного резерва WMS (попыток: ${detail.reservations[0].attempt_count}, частичный резерв запрещён)`
                          : `Резерв СКЛАД-ID: ${detail.reservations[0].external_reserve_id || '—'} (${detail.reservations[0].status}, полный — частичный запрещён)`}
                      </div>
                    )}
                  </div>

                  {/* Active Issues on Order */}
                  {detail.issues.length > 0 && (
                    <div className="bg-white border border-rose-200 rounded-xl p-4 shadow-sm space-y-2">
                      <h3 className="text-xs font-bold text-rose-800 uppercase tracking-wider">
                        Зафиксированные проблемы по заказу
                      </h3>
                      {detail.issues.map((iss) => (
                        <div key={iss.id} className="p-3 rounded-lg bg-rose-50/70 border border-rose-100 text-xs">
                          <div className="flex justify-between font-semibold text-rose-900">
                            <span>{ISSUE_TYPE_LABELS[iss.issue_type]}</span>
                            <span className={iss.is_resolved ? 'text-emerald-700' : 'text-rose-700'}>
                              {iss.is_resolved ? 'Решена' : 'Открыта'}
                            </span>
                          </div>
                          <p className="text-slate-700 mt-1">{iss.description}</p>
                          <div className="text-[11px] text-slate-400 mt-1">
                            {iss.reporter_name} · {formatDateTime(iss.created_at)}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Audit Trail */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
                    <h3 className="text-sm font-bold text-slate-900 mb-3 flex items-center gap-2">
                      <Clock className="w-4 h-4 text-slate-400" /> История статусов (аудит)
                    </h3>
                    <div className="space-y-2.5">
                      {detail.status_history.map((h) => (
                        <div key={h.id} className="flex items-start gap-3 text-xs">
                          <span className="text-slate-400 font-mono shrink-0 w-32">{formatDateTime(h.changed_at)}</span>
                          <div className="min-w-0 flex-1">
                            <span className="font-semibold text-slate-800">
                              {h.old_status ? `${ORDER_STATUS_META[h.old_status]?.label || h.old_status} → ` : ''}
                              {ORDER_STATUS_META[h.new_status]?.label || h.new_status}
                            </span>
                            {h.comment && <div className="text-slate-500 mt-0.5">{h.comment}</div>}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Right Summary Column */}
                <div className="space-y-4">
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
                    <h3 className="text-sm font-bold text-slate-900">Сводка по заказу</h3>
                    <div className="space-y-2.5 text-sm">
                      <div className="flex justify-between">
                        <span className="text-slate-500">Позиций собрано:</span>
                        <span className="font-bold text-emerald-600">
                          {detail.picked_items_count} из {detail.items_count}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Время обработки:</span>
                        <span className="font-semibold text-slate-900">{minutesInWork} мин.</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Код выдачи:</span>
                        <span className="font-mono font-bold text-slate-800">{detail.pickup_code}</span>
                      </div>
                    </div>
                    <div className="pt-3 border-t border-slate-200 flex justify-between items-baseline">
                      <span className="font-bold text-slate-900">Итого:</span>
                      <span className="text-lg font-extrabold text-slate-900">{formatMoney(detail.total_amount)}</span>
                    </div>
                    <div
                      className={`py-2.5 px-3 rounded-lg text-center text-xs font-bold ${
                        detail.payment_status === 'paid'
                          ? 'bg-emerald-100 text-emerald-800'
                          : detail.payment_status === 'refunded'
                            ? 'bg-slate-100 text-slate-700'
                            : 'bg-amber-100 text-amber-800'
                      }`}
                    >
                      {detail.payment_status === 'paid'
                        ? 'Оплата подтверждена'
                        : detail.payment_status === 'refunded'
                          ? 'Возврат средств оформлен'
                          : 'Оплата при получении (ожидает кассы)'}
                    </div>
                  </div>

                  {/* Storage Control Card */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3">
                    <h3 className="text-sm font-bold text-slate-900">Контроль хранения (72 ч)</h3>
                    <div className="space-y-2 text-xs text-slate-600">
                      <div className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          readOnly
                          checked={detail.notifications.some((n) => n.notification_type === 'order_ready')}
                          className="rounded text-[#0073E6]"
                        />
                        <span>Уведомить о готовности (с кодом)</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          readOnly
                          checked={detail.notifications.some((n) => n.notification_type === 'expiring_24h')}
                          className="rounded text-[#0073E6]"
                        />
                        <span>Напомнить за 24 часа до конца</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          readOnly
                          checked={detail.is_extended}
                          className="rounded text-[#0073E6]"
                        />
                        <span>Продление на +24 часа {detail.is_extended ? '(использовано)' : '(доступно 1 раз)'}</span>
                      </div>
                    </div>
                    {detail.storage_expires_at && (
                      <div className="pt-2 border-t border-slate-100 text-xs">
                        <span className="text-slate-400">Хранение до: </span>
                        <span className="font-semibold text-slate-800">{formatDateTime(detail.storage_expires_at)}</span>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {showIssueModal && detail && (
        <IssueModal
          orderNumber={detail.order_number}
          onClose={() => setShowIssueModal(false)}
          onSubmit={handleReportIssue}
        />
      )}

      {showCreateModal && (
        <CreateOrderModal
          onClose={() => setShowCreateModal(false)}
          onCreated={(created) => {
            fetchOrders();
            setSelectedId(created.id);
            showMsg(
              created.status === 'awaiting_picking' ? 'ok' : 'err',
              created.status === 'awaiting_picking'
                ? `Заказ ${created.order_number} создан и полностью зарезервирован в WMS!`
                : `Заказ ${created.order_number} создан, но резерв WMS отклонён (недостаточно остатков) → Требует решения.`,
            );
          }}
        />
      )}
    </div>
  );
}
