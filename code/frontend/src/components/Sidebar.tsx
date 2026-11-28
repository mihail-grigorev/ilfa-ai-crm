import React, { useEffect, useState } from 'react';
import {
  BarChart3,
  CheckSquare,
  FileUp,
  LogOut,
  PhoneCall,
  Settings,
  Trash2,
  UserCog,
  Users,
  type LucideIcon,
} from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest } from '../api';
import { CallTask, NavTab, OffersSummary, ROLE_LABELS, RoleType, User } from '../types';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

interface SidebarProps {
  user: User;
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  onLogout: () => void;
  onUserUpdated: (user: User) => void;
  refreshTrigger?: number;
}

const MENU_ITEMS: {
  id: NavTab;
  label: string;
  icon: LucideIcon;
  roles: RoleType[];
}[] = [
  { id: 'analytics', label: 'Аналитика ROI', icon: BarChart3, roles: ['director'] },
  { id: 'ingestion', label: 'Загрузка .xls / .zip', icon: FileUp, roles: ['admin', 'director'] },
  { id: 'patients', label: 'Пациенты 360°', icon: Users, roles: ['admin', 'operator', 'director'] },
  { id: 'offers', label: 'Модерация офферов', icon: CheckSquare, roles: ['director'] },
  { id: 'call_center', label: 'Заявки оператора', icon: PhoneCall, roles: ['operator', 'director'] },
  { id: 'users', label: 'Пользователи', icon: UserCog, roles: ['admin', 'director'] },
];

export const Sidebar: React.FC<SidebarProps> = ({
  user,
  activeTab,
  onSelectTab,
  onLogout,
  onUserUpdated,
  refreshTrigger = 0,
}) => {
  const visibleItems = MENU_ITEMS.filter((item) => item.roles.includes(user.role));
  const [draftOffersCount, setDraftOffersCount] = useState<number>(0);
  const [newTasksCount, setNewTasksCount] = useState<number>(0);

  const [profileOpen, setProfileOpen] = useState(false);
  const [fullName, setFullName] = useState(user.full_name);
  const [email, setEmail] = useState(user.email);
  const [password, setPassword] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setFullName(user.full_name);
    setEmail(user.email);
  }, [user]);

  useEffect(() => {
    const fetchMeta = async () => {
      if (user.role === 'director') {
        try {
          const summary = await apiRequest<OffersSummary>('/offers/summary');
          setDraftOffersCount(summary.draft ?? 0);
        } catch {
          // ignore
        }
      }

      if (user.role === 'operator' || user.role === 'director') {
        try {
          const newTasks = await apiRequest<CallTask[]>(
            `/call-center/tasks?status=${encodeURIComponent('Новый')}&limit=500`
          );
          setNewTasksCount(newTasks.length);
        } catch {
          // ignore
        }
      }
    };

    void fetchMeta();
    const timer = setInterval(() => void fetchMeta(), 30000);
    return () => clearInterval(timer);
  }, [user.role, activeTab, refreshTrigger]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload: Record<string, string> = {
        full_name: fullName,
        email,
      };
      if (password.trim()) {
        payload.password = password.trim();
      }
      const updated = await apiRequest<User>('/auth/me', {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      onUserUpdated(updated);
      setPassword('');
      setProfileOpen(false);
      toast.success('Профиль обновлён');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления профиля');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteOwnAccount = async () => {
    if (!window.confirm('Вы уверены, что хотите удалить свой аккаунт? Это действие необратимо.')) {
      return;
    }
    setSaving(true);
    try {
      await apiRequest('/auth/me', { method: 'DELETE' });
      toast.info('Ваш аккаунт удалён');
      setProfileOpen(false);
      onLogout();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка удаления аккаунта');
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <aside className="w-64 shrink-0 bg-[var(--bg-surface)] border-r border-[var(--border-subtle)] flex flex-col h-screen sticky top-0 select-none overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center gap-3 shrink-0">
          <div className="w-9 h-9 rounded-xl bg-[var(--bg-elevated)] border border-[var(--border-subtle)] flex items-center justify-center shrink-0">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <defs>
                <linearGradient id="ilfa-cross-grad" x1="2" y1="22" x2="22" y2="2" gradientUnits="userSpaceOnUse">
                  <stop offset="0%" stopColor="#2563EB" />
                  <stop offset="52%" stopColor="#FF2474" />
                  <stop offset="100%" stopColor="#FFC145" />
                </linearGradient>
              </defs>
              <path
                d="M9 3.5C9 2.67 9.67 2 10.5 2H13.5C14.33 2 15 2.67 15 3.5V9H20.5C21.33 9 22 9.67 22 10.5V13.5C22 14.33 21.33 15 20.5 15H15V20.5C15 21.33 14.33 22 13.5 22H10.5C9.67 22 9 21.33 9 20.5V15H3.5C2.67 15 2 14.33 2 13.5V10.5C2 9.67 2.67 9 3.5 9H9V3.5Z"
                fill="url(#ilfa-cross-grad)"
              />
            </svg>
          </div>
          <div className="min-w-0">
            <div className="text-base font-bold gemini-text tracking-tight">IlfaSystem</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          {visibleItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            const badgeCount =
              item.id === 'offers'
                ? draftOffersCount
                : item.id === 'call_center'
                ? newTasksCount
                : 0;

            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-[13px] font-medium transition-colors border ${
                  active
                    ? 'bg-[#4285F4]/15 text-[var(--icon-accent)] border-[#4285F4]/30'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-elevated)] border-transparent'
                }`}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <Icon size={16} strokeWidth={1.75} className="shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                {badgeCount > 0 && (
                  <Badge
                    variant="outline"
                    className={`tabular-nums px-1.5 py-0 text-[10px] h-5 border ${
                      active
                        ? 'bg-[#4285F4]/20 text-[var(--icon-accent)] border-[#4285F4]/40'
                        : 'bg-[var(--bg-elevated)] text-[var(--text-primary)] border-[var(--border-subtle)]'
                    }`}
                  >
                    {badgeCount}
                  </Badge>
                )}
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-[var(--border-subtle)] space-y-3 shrink-0 bg-[var(--bg-surface)]">
          <button
            type="button"
            onClick={() => setProfileOpen(true)}
            title="Настройки профиля"
            className="w-full text-left bg-[var(--bg-app)] hover:bg-[var(--bg-elevated)] border border-[var(--border-subtle)] hover:border-[var(--border-hover)] rounded-xl p-3 space-y-1.5 transition-colors group"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-[var(--text-primary)] truncate">{user.full_name}</span>
              <Settings
                size={15}
                strokeWidth={1.75}
                className="text-[var(--text-secondary)] group-hover:text-[var(--icon-accent)] shrink-0 transition-colors"
              />
            </div>
            <div className="text-[11px] text-[var(--text-secondary)] truncate">{user.email}</div>
            <Badge
              variant="outline"
              className="text-[10px] font-medium px-2 py-0.5 bg-[#4285F4]/10 text-[var(--icon-accent)] border-[#4285F4]/25"
            >
              {ROLE_LABELS[user.role]}
            </Badge>
          </button>

          <Button
            type="button"
            variant="outline"
            onClick={onLogout}
            className="w-full bg-[var(--bg-app)] hover:bg-[var(--bg-elevated)] border-[var(--border-subtle)] hover:border-[var(--border-hover)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] h-9 text-xs gap-2"
          >
            <LogOut size={16} strokeWidth={1.75} />
            <span>Выйти</span>
          </Button>
        </div>
      </aside>

      {/* Own Profile Edit/Delete Dialog */}
      <Dialog open={profileOpen} onOpenChange={setProfileOpen}>
        <DialogContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)] sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Профиль аккаунта</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              Изменение данных профиля, пароля или удаление аккаунта
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveProfile} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="prof-name" className="text-xs text-[var(--text-secondary)]">
                ФИО
              </Label>
              <Input
                id="prof-name"
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="prof-email" className="text-xs text-[var(--text-secondary)]">
                Email
              </Label>
              <Input
                id="prof-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="prof-pass" className="text-xs text-[var(--text-secondary)]">
                Новый пароль (оставьте пустым, если не меняете)
              </Label>
              <Input
                id="prof-pass"
                type="password"
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••"
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <DialogFooter className="pt-2 flex flex-wrap items-center justify-between gap-2 sm:justify-between">
              <Button
                type="button"
                variant="outline"
                disabled={saving}
                onClick={() => void handleDeleteOwnAccount()}
                className="bg-[#F43F5E]/10 hover:bg-[#F43F5E]/20 border-[#F43F5E]/30 text-[#F43F5E] hover:text-[#F43F5E] text-xs gap-1.5"
              >
                <Trash2 size={14} strokeWidth={1.75} />
                <span>Удалить аккаунт</span>
              </Button>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setProfileOpen(false)}
                  className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
                >
                  Отмена
                </Button>
                <Button
                  type="submit"
                  disabled={saving}
                  className="gemini-gradient border-0 text-white font-medium"
                >
                  {saving ? 'Сохранение...' : 'Сохранить'}
                </Button>
              </div>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
};
