import React from 'react';
import {
  AlertTriangle,
  BarChart3,
  ClipboardList,
  FolderTree,
  LogOut,
  PackageCheck,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { ROLE_LABELS } from './StatusBadge';

export type NavSection = 'orders' | 'pickup' | 'catalog' | 'issues' | 'analytics';

interface LayoutProps {
  active: NavSection;
  onSelect: (section: NavSection) => void;
  children: React.ReactNode;
}

const NAV_ITEMS: {
  id: NavSection;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  managerOnly?: boolean;
}[] = [
  { id: 'orders', label: 'Заказы и сборка', icon: ClipboardList },
  { id: 'pickup', label: 'Выдача и хранение', icon: PackageCheck, managerOnly: true },
  { id: 'catalog', label: 'Каталог товаров', icon: FolderTree },
  { id: 'issues', label: 'Проблемы и уведомл.', icon: AlertTriangle },
  { id: 'analytics', label: 'Аналитика OLAP', icon: BarChart3, managerOnly: true },
];

function getInitials(fullName: string): string {
  const parts = fullName.trim().split(/\s+/);
  if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  return fullName.slice(0, 2).toUpperCase();
}

export function Layout({ active, onSelect, children }: LayoutProps) {
  const { employee, logout } = useAuth();
  const isManagerOrAdmin = employee?.role === 'admin' || employee?.role === 'store_manager';

  return (
    <div className="min-h-screen flex bg-[#F4F6FA]">
      {/* Dark Navy Corporate Sidebar */}
      <aside className="w-64 shrink-0 bg-[#0B1324] text-slate-200 flex flex-col justify-between select-none">
        <div>
          {/* Brand Logo */}
          <div className="px-5 py-5 flex items-center gap-3 border-b border-slate-800/80">
            <div className="w-10 h-10 rounded-lg bg-[#0073E6] flex items-center justify-center font-extrabold text-white text-sm tracking-tight shadow-md shadow-blue-900/40">
              ДМ
            </div>
            <div>
              <div className="text-white font-bold text-sm tracking-wide leading-tight">ДЕТСКИЙ МИР</div>
              <div className="text-slate-400 text-xs mt-0.5">ИС «Заказ-ДМ»</div>
            </div>
          </div>

          {/* Navigation */}
          <nav className="px-3 py-5 space-y-1.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = active === item.id;
              const locked = Boolean(item.managerOnly && !isManagerOrAdmin);
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelect(item.id)}
                  className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-all ${
                    isActive
                      ? 'bg-[#17284A] text-white border border-[#0073E6]/70 shadow-sm'
                      : locked
                        ? 'text-slate-500 hover:bg-slate-800/40'
                        : 'text-slate-300 hover:bg-[#131F38] hover:text-white'
                  }`}
                >
                  <span className="flex items-center gap-3 truncate">
                    <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#38BDF8]' : 'text-slate-400'}`} />
                    <span className="truncate">{item.label}</span>
                  </span>
                  {locked && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">403</span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Bottom Employee Profile */}
        {employee && (
          <div className="p-4 border-t border-slate-800/80 bg-[#080E1B]">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-full bg-[#0073E6] text-white flex items-center justify-center text-xs font-bold shrink-0">
                {getInitials(employee.full_name)}
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-sm font-semibold text-white truncate">{employee.full_name}</div>
                <div className="text-xs text-slate-400 truncate">
                  {ROLE_LABELS[employee.role]}
                  {employee.store ? ` · ${employee.store.store_code}` : ''}
                </div>
              </div>
              <button
                type="button"
                onClick={() => logout()}
                title="Выйти из системы"
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-[1440px] mx-auto p-6">{children}</div>
      </main>
    </div>
  );
}
