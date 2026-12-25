import { useState } from 'react';
import { Layout, type NavSection } from './components/Layout';
import { LoginPage } from './components/LoginPage';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AnalyticsOlapPage } from './pages/AnalyticsOlapPage';
import { CatalogPage } from './pages/CatalogPage';
import { IssuesNotificationsPage } from './pages/IssuesNotificationsPage';
import { OrdersPickingPage } from './pages/OrdersPickingPage';
import { PickupStoragePage } from './pages/PickupStoragePage';

function WorkspaceApp() {
  const { employee, loading } = useAuth();
  const [section, setSection] = useState<NavSection>('orders');

  if (loading) {
    return (
      <div className="min-h-screen bg-[#0B1324] flex items-center justify-center text-slate-300 text-sm">
        Загрузка АРМ ИС «Заказ-ДМ»...
      </div>
    );
  }

  if (!employee) {
    return <LoginPage />;
  }

  return (
    <Layout active={section} onSelect={setSection}>
      {section === 'orders' && <OrdersPickingPage />}
      {section === 'pickup' && <PickupStoragePage />}
      {section === 'catalog' && <CatalogPage />}
      {section === 'issues' && <IssuesNotificationsPage />}
      {section === 'analytics' && <AnalyticsOlapPage />}
    </Layout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <WorkspaceApp />
    </AuthProvider>
  );
}
