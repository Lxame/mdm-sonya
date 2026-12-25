import type { EmployeeRole, IssueType, NotificationStatus, OrderStatus, PaymentStatus } from '../types';

export const ROLE_LABELS: Record<EmployeeRole, string> = {
  admin: 'Администратор',
  store_manager: 'Управляющий ПВЗ',
  picker: 'Сборщик заказов',
  stock_specialist: 'Специалист по остаткам',
};

export const ORDER_STATUS_META: Record<OrderStatus, { label: string; cls: string }> = {
  registered: { label: 'Зарегистрирован', cls: 'bg-slate-100 text-slate-700' },
  awaiting_picking: { label: 'Ожидает сборки', cls: 'bg-sky-100 text-sky-800' },
  requires_decision: { label: 'Требует решения', cls: 'bg-rose-100 text-rose-800' },
  picking: { label: 'Сборка позиций', cls: 'bg-blue-100 text-blue-800' },
  ready_for_pickup: { label: 'Готов к выдаче', cls: 'bg-emerald-100 text-emerald-800' },
  expired: { label: 'Просрочен', cls: 'bg-rose-100 text-rose-800' },
  issued: { label: 'Выдан', cls: 'bg-emerald-100 text-emerald-900' },
  cancelled: { label: 'Отменён', cls: 'bg-slate-200 text-slate-700' },
};

export const ISSUE_TYPE_LABELS: Record<IssueType, string> = {
  out_of_stock: 'Нет в наличии',
  stock_discrepancy: 'Расхождение остатка',
  damaged: 'Повреждена упаковка / брак',
  mismatch: 'Пересортица товара',
  reserve_failed: 'Отказ резерва WMS',
};

export const PAYMENT_STATUS_META: Record<PaymentStatus, { label: string; cls: string }> = {
  paid: { label: 'Оплачен', cls: 'bg-emerald-100 text-emerald-800' },
  pending: { label: 'Ожидает оплаты', cls: 'bg-amber-100 text-amber-800' },
  failed: { label: 'Ошибка оплаты', cls: 'bg-rose-100 text-rose-800' },
  refunded: { label: 'Возврат', cls: 'bg-slate-100 text-slate-700' },
};

export const NOTIF_STATUS_META: Record<NotificationStatus, { label: string; cls: string }> = {
  sent: { label: 'Отправлено', cls: 'bg-emerald-100 text-emerald-800' },
  planned: { label: 'Запланировано', cls: 'bg-amber-100 text-amber-800' },
  failed: { label: 'Ошибка', cls: 'bg-rose-100 text-rose-800' },
};

export const NOTIF_TYPE_LABELS: Record<string, string> = {
  order_ready: 'Заказ готов к выдаче (код)',
  expiring_24h: 'Напоминание за 24 часа',
  expired: 'Срок хранения истёк',
  cancelled: 'Заказ отменён',
};

export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  const meta = ORDER_STATUS_META[status] || { label: status, cls: 'bg-slate-100 text-slate-700' };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${meta.cls}`}>
      {meta.label}
    </span>
  );
}

export function StorageBadge({ badge }: { badge: 'Готов' | 'Истекает' | 'Просрочен' }) {
  const cls =
    badge === 'Готов'
      ? 'bg-emerald-100 text-emerald-800'
      : badge === 'Истекает'
        ? 'bg-amber-100 text-amber-800'
        : 'bg-rose-100 text-rose-800';
  return (
    <span className={`inline-flex items-center justify-center min-w-[92px] px-3 py-1 rounded-md text-xs font-semibold ${cls}`}>
      {badge}
    </span>
  );
}
