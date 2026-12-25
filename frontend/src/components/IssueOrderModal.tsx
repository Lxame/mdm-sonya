import React, { useState } from 'react';
import { CheckCircle2, CreditCard, Printer, X } from 'lucide-react';
import { api, formatMoney } from '../api/client';
import type { OrderDetail, PickupOrderItem } from '../types';

interface IssueOrderModalProps {
  initialOrder?: PickupOrderItem | null;
  onClose: () => void;
  onIssued: (order: OrderDetail) => void;
}

export function IssueOrderModal({ initialOrder, onClose, onIssued }: IssueOrderModalProps) {
  const [orderNumber, setOrderNumber] = useState(initialOrder?.order_number || '');
  const [pickupCode, setPickupCode] = useState('');
  const [paymentPaid, setPaymentPaid] = useState(initialOrder ? initialOrder.payment_status === 'paid' : true);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [issuedOrder, setIssuedOrder] = useState<OrderDetail | null>(null);

  const handleConfirmPosPayment = async () => {
    if (!initialOrder) return;
    setError('');
    setLoading(true);
    try {
      await api.confirmPayment(initialOrder.id);
      setPaymentPaid(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка подтверждения оплаты');
    } finally {
      setLoading(false);
    }
  };

  const handleIssue = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (!/^\d{6}$/.test(pickupCode.trim())) {
      setError('Код выдачи должен состоять строго из 6 цифр.');
      return;
    }
    setLoading(true);
    try {
      const res = initialOrder
        ? await api.issueOrder(initialOrder.id, pickupCode.trim(), orderNumber.trim())
        : await api.issueByNumberAndCode(orderNumber.trim(), pickupCode.trim());
      setIssuedOrder(res);
      onIssued(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Отказ в выдаче заказа');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-md overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <h3 className="text-base font-bold text-slate-900">Оформление выдачи заказа (Ф6)</h3>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-600">
            <X className="w-5 h-5" />
          </button>
        </div>

        {issuedOrder ? (
          <div className="p-6 text-center space-y-4">
            <CheckCircle2 className="w-12 h-12 text-emerald-500 mx-auto" />
            <div>
              <h4 className="text-lg font-bold text-slate-900">Заказ {issuedOrder.order_number} выдан!</h4>
              <p className="text-sm text-slate-500 mt-1">
                Складской резерв переведён в статус <code>completed</code>.
              </p>
            </div>
            <div className="flex justify-center gap-3 pt-2">
              <a
                href={`/api/orders/${issuedOrder.id}/receipt`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-sm font-semibold"
              >
                <Printer className="w-4 h-4" /> Печать талона (В1)
              </a>
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-lg border border-slate-300 text-slate-700 text-sm font-medium hover:bg-slate-50"
              >
                Закрыть
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleIssue} className="p-6 space-y-4">
            {initialOrder && (
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1">
                <div className="flex justify-between">
                  <span className="text-slate-500">Покупатель:</span>
                  <span className="font-semibold text-slate-800">{initialOrder.customer_name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Сумма заказа:</span>
                  <span className="font-bold text-slate-900">{formatMoney(initialOrder.total_amount)}</span>
                </div>
                <div className="flex justify-between items-center pt-1">
                  <span className="text-slate-500">Оплата:</span>
                  {paymentPaid ? (
                    <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-semibold">
                      Оплачен
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={handleConfirmPosPayment}
                      disabled={loading}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-500 hover:bg-amber-600 text-white font-semibold"
                    >
                      <CreditCard className="w-3.5 h-3.5" /> Подтвердить оплату на кассе
                    </button>
                  )}
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Номер заказа</label>
              <input
                type="text"
                value={orderNumber}
                onChange={(e) => setOrderNumber(e.target.value)}
                required
                placeholder="DM-2026-4801"
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm font-mono"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Код выдачи покупателя (строго 6 цифр)
              </label>
              <input
                type="text"
                maxLength={6}
                value={pickupCode}
                onChange={(e) => setPickupCode(e.target.value.replace(/\D/g, ''))}
                required
                placeholder="195422"
                className="w-full px-3 py-2.5 border border-slate-300 rounded-lg text-base font-mono tracking-[0.25em] text-center focus:ring-2 focus:ring-[#0073E6]"
              />
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
                {error}
              </div>
            )}

            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-lg border border-slate-300 text-slate-700 text-sm font-medium hover:bg-slate-50"
              >
                Отмена
              </button>
              <button
                type="submit"
                disabled={loading}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold disabled:opacity-60"
              >
                {loading ? 'Проверка...' : 'Подтвердить выдачу'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
