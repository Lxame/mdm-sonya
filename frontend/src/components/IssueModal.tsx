import React, { useState } from 'react';
import { X } from 'lucide-react';
import type { IssueType } from '../types';
import { ISSUE_TYPE_LABELS } from './StatusBadge';

interface IssueModalProps {
  orderNumber: string;
  onClose: () => void;
  onSubmit: (issueType: IssueType, description: string) => Promise<void>;
}

const ISSUE_OPTIONS: IssueType[] = ['out_of_stock', 'damaged', 'mismatch', 'stock_discrepancy', 'reserve_failed'];

export function IssueModal({ orderNumber, onClose, onSubmit }: IssueModalProps) {
  const [issueType, setIssueType] = useState<IssueType>('damaged');
  const [description, setDescription] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = description.trim();
    if (trimmed.length < 5 || trimmed.length > 500) {
      setError('Комментарий обязателен и должен содержать от 5 до 500 символов.');
      return;
    }
    setError('');
    setSaving(true);
    try {
      await onSubmit(issueType, trimmed);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка регистрации проблемы');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <h3 className="text-base font-bold text-slate-900">Регистрация проблемы — {orderNumber}</h3>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-600">
            <X className="w-5 h-5" />
          </button>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">Тип проблемы (Ф4)</label>
            <select
              value={issueType}
              onChange={(e) => setIssueType(e.target.value as IssueType)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-[#0073E6]"
            >
              {ISSUE_OPTIONS.map((t) => (
                <option key={t} value={t}>
                  {ISSUE_TYPE_LABELS[t]}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              Описание расхождения (5–500 символов)
            </label>
            <textarea
              rows={4}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Укажите SKU и суть обнаруженного дефекта или расхождения остатков..."
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-[#0073E6]"
            />
            <div className="text-xs text-slate-400 mt-1 text-right">{description.trim().length} / 500</div>
          </div>

          {error && <div className="p-2.5 rounded-lg bg-rose-50 text-rose-700 text-xs">{error}</div>}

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
              className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold disabled:opacity-60"
            >
              {saving ? 'Сохранение...' : 'Зафиксировать проблему'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
