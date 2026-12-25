import React, { useEffect, useState } from 'react';
import { Plus, Trash2, X } from 'lucide-react';
import { api, formatMoney } from '../api/client';
import type { Customer, OrderDetail, PaymentMethod, PaymentStatus, Product, Store } from '../types';

interface CreateOrderModalProps {
  onClose: () => void;
  onCreated: (order: OrderDetail) => void;
}

export function CreateOrderModal({ onClose, onCreated }: CreateOrderModalProps) {
  const [stores, setStores] = useState<Store[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [products, setProducts] = useState<Product[]>([]);

  const [orderNumber, setOrderNumber] = useState(() => `DM-2026-${Math.floor(5000 + Math.random() * 4999)}`);
  const [storeId, setStoreId] = useState<number>(1);
  const [customerId, setCustomerId] = useState<number>(1);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>('prepaid');
  const [paymentStatus, setPaymentStatus] = useState<PaymentStatus>('paid');
  const [rows, setRows] = useState<{ product_id: number; quantity: number }[]>([{ product_id: 1, quantity: 1 }]);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    Promise.all([api.getStores(), api.getCustomers(), api.getProducts()]).then(([st, cu, pr]) => {
      setStores(st);
      setCustomers(cu);
      setProducts(pr);
      if (st[0]) setStoreId(st[0].id);
      if (cu[0]) setCustomerId(cu[0].id);
      if (pr[0]) setRows([{ product_id: pr[0].id, quantity: 1 }]);
    });
  }, []);

  const addRow = () => {
    const unused = products.find((p) => !rows.some((r) => r.product_id === p.id));
    if (unused) setRows([...rows, { product_id: unused.id, quantity: 1 }]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      const created = await api.createOrder({
        order_number: orderNumber.trim(),
        store_id: storeId,
        customer_id: customerId,
        payment_method: paymentMethod,
        payment_status: paymentMethod === 'on_pickup' ? 'pending' : paymentStatus,
        items: rows,
        auto_reserve: true,
      });
      onCreated(created);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка создания заказа');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-2xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <div>
            <h3 className="text-base font-bold text-slate-900">Приём нового интернет-заказа (Ф1)</h3>
            <p className="text-xs text-slate-500">Автоматически запрашивается полный складской резерв в WMS</p>
          </div>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-600">
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Номер заказа</label>
              <input
                type="text"
                value={orderNumber}
                onChange={(e) => setOrderNumber(e.target.value)}
                required
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Магазин самовывоза</label>
              <select
                value={storeId}
                onChange={(e) => setStoreId(Number(e.target.value))}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              >
                {stores.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.store_code} — {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Покупатель</label>
              <select
                value={customerId}
                onChange={(e) => setCustomerId(Number(e.target.value))}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              >
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name} ({c.phone})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Способ оплаты</label>
              <select
                value={paymentMethod}
                onChange={(e) => {
                  const m = e.target.value as PaymentMethod;
                  setPaymentMethod(m);
                  setPaymentStatus(m === 'prepaid' ? 'paid' : 'pending');
                }}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              >
                <option value="prepaid">Онлайн (оплачен)</option>
                <option value="on_pickup">При получении на кассе</option>
              </select>
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-semibold text-slate-600">Состав заказа</label>
              <button
                type="button"
                onClick={addRow}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#0073E6] hover:underline"
              >
                <Plus className="w-3.5 h-3.5" /> Добавить товар
              </button>
            </div>
            <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
              {rows.map((row, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <select
                    value={row.product_id}
                    onChange={(e) => {
                      const next = [...rows];
                      next[idx].product_id = Number(e.target.value);
                      setRows(next);
                    }}
                    className="flex-1 px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  >
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.sku} — {p.name} ({formatMoney(p.price)}, ост. {p.stock_qty} шт.)
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min={1}
                    value={row.quantity}
                    onChange={(e) => {
                      const next = [...rows];
                      next[idx].quantity = Math.max(1, Number(e.target.value) || 1);
                      setRows(next);
                    }}
                    className="w-20 px-2.5 py-2 border border-slate-300 rounded-lg text-sm text-center"
                  />
                  {rows.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setRows(rows.filter((_, i) => i !== idx))}
                      className="p-2 text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          {error && <div className="p-3 rounded-lg bg-rose-50 text-rose-700 text-xs">{error}</div>}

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
              disabled={saving}
              className="px-4 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-sm font-semibold disabled:opacity-60"
            >
              {saving ? 'Регистрация и резерв...' : 'Создать и зарезервировать'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
