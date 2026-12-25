import React, { useState } from 'react';
import { Lock, User } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const DEMO_USERS = [
  { login: 'mgr_msk001', label: 'Управляющий ПВЗ (DM-MSK-001)', role: 'store_manager' },
  { login: 'admin_sys', label: 'Системный администратор', role: 'admin' },
  { login: 'pick_msk001', label: 'Сборщик (Ф1–Ф4, без OLAP)', role: 'picker' },
  { login: 'stock_msk002', label: 'Специалист по остаткам', role: 'stock_specialist' },
];

export function LoginPage() {
  const { login } = useAuth();
  const [username, setUsername] = useState('mgr_msk001');
  const [password, setPassword] = useState('dm_password_2026');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      await login(username, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка входа');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0B1324] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-2xl overflow-hidden">
        <div className="bg-gradient-to-r from-[#0073E6] to-[#005BB8] px-8 py-6 text-white">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl bg-white/15 backdrop-blur flex items-center justify-center font-extrabold text-lg">
              ДМ
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">ИС «Заказ-ДМ»</h1>
              <p className="text-xs text-blue-100">АРМ сотрудника ПВЗ и сборки · «Детский мир»</p>
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="p-8 space-y-5">
          <div>
            <label className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1.5">
              Логин сотрудника
            </label>
            <div className="relative">
              <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                className="w-full pl-10 pr-4 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0073E6] focus:border-transparent"
                placeholder="mgr_msk001"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1.5">
              Пароль
            </label>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full pl-10 pr-4 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-[#0073E6] focus:border-transparent"
                placeholder="••••••••"
              />
            </div>
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-sm">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 px-4 bg-[#0073E6] hover:bg-[#005BB8] disabled:opacity-60 text-white font-semibold rounded-lg text-sm transition-colors shadow-sm"
          >
            {submitting ? 'Выполняется вход...' : 'Войти в АРМ'}
          </button>

          <div className="pt-4 border-t border-slate-200">
            <div className="text-xs font-semibold text-slate-500 mb-2">
              Демо-учётные записи (пароль: <code className="bg-slate-100 px-1.5 py-0.5 rounded">dm_password_2026</code>):
            </div>
            <div className="grid grid-cols-1 gap-1.5">
              {DEMO_USERS.map((u) => (
                <button
                  key={u.login}
                  type="button"
                  onClick={() => {
                    setUsername(u.login);
                    setPassword('dm_password_2026');
                  }}
                  className="text-left px-3 py-1.5 rounded-lg border border-slate-200 hover:border-[#0073E6] hover:bg-blue-50/50 transition-colors flex items-center justify-between text-xs"
                >
                  <span className="font-mono font-semibold text-slate-800">{u.login}</span>
                  <span className="text-slate-500">{u.label}</span>
                </button>
              ))}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
