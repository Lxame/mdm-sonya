import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Employee } from '../types';

interface AuthContextValue {
  employee: Employee | null;
  loading: boolean;
  login: (login: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [employee, setEmployee] = useState<Employee | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .me()
      .then((emp) => setEmployee(emp))
      .catch(() => setEmployee(null))
      .finally(() => setLoading(false));
  }, []);

  const login = async (loginStr: string, password: string) => {
    const res = await api.login(loginStr, password);
    setEmployee(res.employee);
  };

  const logout = async () => {
    await api.logout();
    setEmployee(null);
  };

  return (
    <AuthContext.Provider value={{ employee, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
