import { Suspense, lazy, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { apiRequest, getStoredToken, setStoredToken } from './api';
import { BrandMark } from './components/BrandMark';
import { CallCenterView } from './components/CallCenterView';
import { IngestionView } from './components/IngestionView';
import { LoginView } from './components/LoginView';
import { OffersView } from './components/OffersView';
import { PatientsView } from './components/PatientsView';
import { MENU_ITEMS, Sidebar } from './components/Sidebar';
import { ThemeToggle } from './components/ThemeToggle';
import { UsersView } from './components/UsersView';
import { Toaster } from '@/components/ui/sonner';
import { NavTab, RoleType, User } from './types';

// Recharts нужен только руководителю — грузим аналитику отдельным чанком
const AnalyticsView = lazy(() =>
  import('./components/AnalyticsView').then((m) => ({ default: m.AnalyticsView }))
);

function defaultTabForRole(role: RoleType): NavTab {
  switch (role) {
    case 'director':
      return 'analytics';
    case 'admin':
      return 'ingestion';
    case 'marketer':
      return 'offers';
    case 'operator':
      return 'call_center';
  }
}

const TAB_TITLES: Record<NavTab, string> = {
  analytics: 'Аналитика и ROI',
  ingestion: 'Загрузка выгрузок МИС',
  patients: 'Пациенты 360°',
  offers: 'Модерация AI-офферов',
  call_center: 'Заявки оператора',
  users: 'Пользователи и доступ',
};

function canOpen(role: RoleType, tab: NavTab) {
  return MENU_ITEMS.some((item) => item.id === tab && item.roles.includes(role));
}

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [activeTab, setActiveTab] = useState<NavTab>('patients');
  const [selectedPatientId, setSelectedPatientId] = useState<string | null>(null);
  const [sidebarRefresh, setSidebarRefresh] = useState(0);

  const selectTab = (tab: NavTab) => {
    if (user && !canOpen(user.role, tab)) return;
    setActiveTab(tab);
  };

  const openPatient360 = (patientId: string) => {
    setSelectedPatientId(patientId);
    setActiveTab('patients');
  };

  useEffect(() => {
    const initAuth = async () => {
      const token = getStoredToken();
      if (!token) {
        setCheckingAuth(false);
        return;
      }
      try {
        const me = await apiRequest<User>('/auth/me');
        setUser(me);
        setActiveTab(defaultTabForRole(me.role));
        void window.electronAPI?.setAuthToken(token);
      } catch {
        setStoredToken(null);
      } finally {
        setCheckingAuth(false);
      }
    };
    void initAuth();
  }, []);

  if (checkingAuth) {
    return (
      <div
        role="status"
        className="relative min-h-screen flex flex-col items-center justify-center gap-4 text-sm text-[var(--text-secondary)]"
      >
        <div aria-hidden="true" className="ambient" />
        <BrandMark size={44} className="relative" />
        <span className="relative">Загрузка Ilfa One…</span>
      </div>
    );
  }

  if (!user) {
    return (
      <>
        <LoginView
          onSuccess={(loggedUser) => {
            setUser(loggedUser);
            setActiveTab(defaultTabForRole(loggedUser.role));
          }}
        />
        <Toaster position="bottom-right" />
      </>
    );
  }

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    toast.info('Вы вышли из системы');
  };

  const triggerSidebarRefresh = () => setSidebarRefresh((c) => c + 1);

  return (
    <>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-md focus:bg-[var(--bg-surface)] focus:px-4 focus:py-2 focus:text-sm focus:shadow-lg"
      >
        Перейти к содержимому
      </a>
      <div aria-hidden="true" className="ambient" />
      <div className="relative h-screen overflow-hidden flex gap-3 p-3 text-[var(--text-primary)]">
        <Sidebar
          user={user}
          activeTab={activeTab}
          onSelectTab={selectTab}
          onLogout={handleLogout}
          onUserUpdated={setUser}
          refreshTrigger={sidebarRefresh}
        />

        <div className="flex-1 min-w-0 h-full flex flex-col gap-3 overflow-hidden">
          <header className="glass h-14 shrink-0 rounded-[1.25rem] pl-6 pr-2 flex items-center justify-between gap-4">
            <h1 className="text-sm font-medium text-[var(--text-secondary)] truncate">
              {TAB_TITLES[activeTab]}
            </h1>
            <ThemeToggle />
          </header>

          <main id="main-content" tabIndex={-1} className="relative flex-1 min-w-0 px-3 pt-5 pb-10 lg:px-6 overflow-y-auto rounded-[1.25rem] focus:outline-none">
            {/* Луч сканера: один проход при смене раздела */}
            <div key={activeTab} aria-hidden="true" className="scan-beam" />
            <div className="max-w-7xl mx-auto">
              {activeTab === 'ingestion' && canOpen(user.role, 'ingestion') && (
                <IngestionView onNavigate={selectTab} userRole={user.role} />
              )}
              {activeTab === 'patients' && canOpen(user.role, 'patients') && (
                <PatientsView
                  initialPatientId={selectedPatientId}
                  onClearInitialPatient={() => setSelectedPatientId(null)}
                  onDataChanged={triggerSidebarRefresh}
                  userRole={user.role}
                />
              )}
              {activeTab === 'offers' && canOpen(user.role, 'offers') && (
                <OffersView onOpenPatient={openPatient360} onDataChanged={triggerSidebarRefresh} />
              )}
              {activeTab === 'call_center' && canOpen(user.role, 'call_center') && (
                <CallCenterView
                  onOpenPatient={openPatient360}
                  onDataChanged={triggerSidebarRefresh}
                />
              )}
              {activeTab === 'analytics' && canOpen(user.role, 'analytics') && (
                <Suspense
                  fallback={
                    <div role="status" className="p-12 text-center text-sm text-[var(--text-secondary)]">
                      Загрузка аналитики…
                    </div>
                  }
                >
                  <AnalyticsView onNavigate={selectTab} />
                </Suspense>
              )}
              {activeTab === 'users' && canOpen(user.role, 'users') && (
                <UsersView currentUserId={user.id} />
              )}
            </div>
          </main>
        </div>
      </div>
      <Toaster position="bottom-right" />
    </>
  );
}

export default App;
