import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { apiRequest, getStoredToken, setStoredToken } from './api';
import { AnalyticsView } from './components/AnalyticsView';
import { CallCenterView } from './components/CallCenterView';
import { IngestionView } from './components/IngestionView';
import { LoginView } from './components/LoginView';
import { OffersView } from './components/OffersView';
import { PatientsView } from './components/PatientsView';
import { Sidebar } from './components/Sidebar';
import { ThemeToggle } from './components/ThemeToggle';
import { UsersView } from './components/UsersView';
import { Toaster } from '@/components/ui/sonner';
import { Badge } from '@/components/ui/badge';
import { NavTab, ROLE_LABELS, RoleType, User } from './types';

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
  ingestion: 'Загрузка данных (Ingestion)',
  patients: 'Пациенты 360°',
  offers: 'Модерация AI-офферов',
  call_center: 'Заявки оператора (Колл-центр)',
  users: 'Пользователи и доступ',
};

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [activeTab, setActiveTab] = useState<NavTab>('patients');
  const [selectedPatientId, setSelectedPatientId] = useState<string | null>(null);
  const [sidebarRefresh, setSidebarRefresh] = useState(0);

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
      <div className="min-h-screen bg-[var(--bg-app)] flex items-center justify-center text-sm text-[var(--text-secondary)]">
        Загрузка Ильфа AI-CRM...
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
      <div className="h-screen overflow-hidden bg-[var(--bg-app)] flex text-[var(--text-primary)]">
        <Sidebar
          user={user}
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          onLogout={handleLogout}
          onUserUpdated={setUser}
          refreshTrigger={sidebarRefresh}
        />

        <div className="flex-1 min-w-0 h-screen flex flex-col overflow-hidden">
          <header className="h-14 shrink-0 border-b border-[var(--border-subtle)] bg-[var(--bg-app)]/90 backdrop-blur-md px-6 lg:px-8 flex items-center justify-between">
            <div className="flex items-center gap-3 min-w-0">
              <h1 className="text-sm font-medium text-[var(--text-primary)] truncate">
                {TAB_TITLES[activeTab]}
              </h1>
            </div>
            <div className="flex items-center gap-3">
              <ThemeToggle />
              <Badge
                variant="outline"
                className="text-[11px] font-normal bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-subtle)]"
              >
                {ROLE_LABELS[user.role]}
              </Badge>
            </div>
          </header>

          <main className="flex-1 min-w-0 p-6 lg:p-8 overflow-y-auto">
            <div className="max-w-7xl mx-auto">
              {activeTab === 'ingestion' && (user.role === 'admin' || user.role === 'director') && (
                <IngestionView onNavigate={setActiveTab} userRole={user.role} />
              )}
              {activeTab === 'patients' && (
                <PatientsView
                  initialPatientId={selectedPatientId}
                  onClearInitialPatient={() => setSelectedPatientId(null)}
                  onDataChanged={triggerSidebarRefresh}
                  userRole={user.role}
                />
              )}
              {activeTab === 'offers' && (user.role === 'director' || user.role === 'marketer') && (
                <OffersView onOpenPatient={openPatient360} onDataChanged={triggerSidebarRefresh} />
              )}
              {activeTab === 'call_center' &&
                (user.role === 'operator' || user.role === 'director' || user.role === 'marketer') && (
                  <CallCenterView
                    onOpenPatient={openPatient360}
                    readOnly={user.role === 'marketer'}
                    onDataChanged={triggerSidebarRefresh}
                  />
                )}
              {activeTab === 'analytics' && user.role === 'director' && (
                <AnalyticsView onNavigate={setActiveTab} />
              )}
              {activeTab === 'users' && (user.role === 'admin' || user.role === 'director') && (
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
