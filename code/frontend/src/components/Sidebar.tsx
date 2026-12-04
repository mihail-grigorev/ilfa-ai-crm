import React, { useEffect, useState } from 'react';
import {
  BarChart3,
  CheckSquare,
  FileUp,
  LogOut,
  PhoneCall,
  Trash2,
  UserCog,
  Users,
  type LucideIcon,
} from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest } from '../api';
import { CallTask, NavTab, OffersSummary, ROLE_LABELS, RoleType, User } from '../types';
import { BrandLockup } from './BrandMark';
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

// Доступ к разделам совпадает с правами API (require_roles на бэкенде)
export const MENU_ITEMS: {
  id: NavTab;
  label: string;
  icon: LucideIcon;
  roles: RoleType[];
}[] = [
  { id: 'analytics', label: 'Аналитика и ROI', icon: BarChart3, roles: ['director'] },
  { id: 'ingestion', label: 'Загрузка выгрузок', icon: FileUp, roles: ['admin', 'director'] },
  { id: 'patients', label: 'Пациенты 360°', icon: Users, roles: ['admin', 'marketer', 'operator', 'director'] },
  { id: 'offers', label: 'Модерация офферов', icon: CheckSquare, roles: ['marketer', 'director'] },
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
      if (user.role === 'marketer' || user.role === 'director') {
        try {
          const summary = await apiRequest<OffersSummary>('/offers/summary');
          setDraftOffersCount(summary.draft ?? 0);
        } catch {
          // счётчик не критичен
        }
      }

      if (user.role === 'operator' || user.role === 'director') {
        try {
          const newTasks = await apiRequest<CallTask[]>(
            `/call-center/tasks?status=${encodeURIComponent('Новый')}&limit=500`
          );
          setNewTasksCount(newTasks.length);
        } catch {
          // счётчик не критичен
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
    if (!window.confirm('Удалить ваш аккаунт? Это действие необратимо.')) {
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

  const initials = user.full_name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join('');

  return (
    <>
      <aside className="glass w-[15.5rem] shrink-0 flex flex-col h-full select-none overflow-hidden rounded-[1.6rem] text-[var(--text-primary)]">
        <div className="px-5 h-16 flex items-center gap-3 shrink-0 border-b border-[var(--border-subtle)]">
          <BrandLockup size={34} />
        </div>

        <nav aria-label="Разделы" className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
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
                aria-current={active ? 'page' : undefined}
                className={`w-full flex items-center justify-between gap-2 px-3 h-10 rounded-full text-[13.5px] transition-colors ${
                  active
                    ? 'ink-fill font-medium'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-elevated)]'
                }`}
              >
                <span className="flex items-center gap-3 min-w-0">
                  <Icon size={17} strokeWidth={1.75} className="shrink-0" aria-hidden="true" />
                  <span className="truncate">{item.label}</span>
                </span>
                {badgeCount > 0 && (
                  <span
                    className="min-w-5 h-5 px-1.5 rounded-full ai-fill text-[11px] font-semibold tabular-nums inline-flex items-center justify-center"
                    aria-label={`${badgeCount} новых`}
                  >
                    {badgeCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="p-3 shrink-0 border-t border-[var(--border-subtle)]">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setProfileOpen(true)}
              aria-label="Настройки профиля"
              className="flex-1 min-w-0 flex items-center gap-3 rounded-xl p-2 text-left hover:bg-[var(--bg-elevated)] transition-colors"
            >
              <span className="negative w-9 h-9 shrink-0 rounded-full text-[11px] font-display font-medium inline-flex items-center justify-center">
                {initials || '?'}
              </span>
              <span className="min-w-0">
                <span className="block text-[13px] font-medium truncate">{user.full_name}</span>
                <span className="block text-[11px] leading-tight text-[var(--text-secondary)]">{ROLE_LABELS[user.role]}</span>
              </span>
            </button>
            <button
              type="button"
              onClick={onLogout}
              aria-label="Выйти из системы"
              title="Выйти"
              className="w-9 h-9 shrink-0 rounded-full inline-flex items-center justify-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-elevated)] transition-colors"
            >
              <LogOut size={16} strokeWidth={1.75} aria-hidden="true" />
            </button>
          </div>
        </div>
      </aside>

      {/* Профиль: изменение данных и удаление аккаунта */}
      <Dialog open={profileOpen} onOpenChange={setProfileOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Профиль аккаунта</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              Вы вошли как {user.email}, роль: {ROLE_LABELS[user.role].toLowerCase()}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveProfile} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="prof-name" className="text-xs text-[var(--text-secondary)]">
                ФИО
              </Label>
              <Input
                id="prof-name"
                name="name"
                autoComplete="name"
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
                name="email"
                autoComplete="email"
                spellCheck={false}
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
                name="new-password"
                autoComplete="new-password"
                type="password"
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Минимум 6 символов…"
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <DialogFooter className="pt-2 flex flex-wrap items-center justify-between gap-2 sm:justify-between sm:space-x-0">
              <Button
                type="button"
                variant="ghost"
                disabled={saving}
                onClick={() => void handleDeleteOwnAccount()}
                className="text-danger hover:text-danger hover:bg-danger/10 text-xs gap-1.5"
              >
                <Trash2 size={14} strokeWidth={1.75} aria-hidden="true" />
                <span>Удалить аккаунт</span>
              </Button>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setProfileOpen(false)}
                  className="bg-[var(--bg-surface)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
                >
                  Отмена
                </Button>
                <Button type="submit" disabled={saving} className="brand-fill border-0 font-medium">
                  {saving ? 'Сохранение…' : 'Сохранить профиль'}
                </Button>
              </div>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
};
