import type { OrderStatus } from '../types';

const STEPS = [
  { id: 1, label: '1. Резерв подтверждён' },
  { id: 2, label: '2. Сборка позиций' },
  { id: 3, label: '3. Готов к выдаче' },
  { id: 4, label: '4. Выдан' },
];

function getStepState(status: OrderStatus, stepId: number): 'done' | 'active' | 'error' | 'pending' {
  if (status === 'cancelled') return stepId === 1 ? 'error' : 'pending';
  if (status === 'requires_decision') {
    if (stepId === 1) return 'error';
    return 'pending';
  }
  const orderLevel: Record<OrderStatus, number> = {
    registered: 0,
    awaiting_picking: 1,
    picking: 2,
    ready_for_pickup: 3,
    expired: 3,
    issued: 4,
    requires_decision: 1,
    cancelled: 0,
  };
  const current = orderLevel[status] ?? 0;
  if (status === 'issued') return 'done';
  if (stepId < current) return 'done';
  if (stepId === current) {
    if (status === 'awaiting_picking') return 'done';
    if (status === 'expired') return 'error';
    return 'active';
  }
  return 'pending';
}

export function OrderStepper({ status }: { status: OrderStatus }) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-3 grid grid-cols-2 lg:grid-cols-4 gap-2.5 shadow-sm">
      {STEPS.map((step) => {
        const st = getStepState(status, step.id);
        const cls =
          st === 'done'
            ? 'bg-emerald-100/90 text-emerald-900 border-emerald-200'
            : st === 'active'
              ? 'bg-sky-100 text-dm-blue border-sky-200 ring-1 ring-dm-blue/30'
              : st === 'error'
                ? 'bg-rose-100 text-rose-800 border-rose-200'
                : 'bg-slate-100 text-slate-400 border-slate-200/70';
        return (
          <div
            key={step.id}
            className={`px-3.5 py-2.5 rounded-lg border text-center text-xs sm:text-sm font-semibold transition-colors ${cls}`}
          >
            {step.label}
          </div>
        );
      })}
    </div>
  );
}
