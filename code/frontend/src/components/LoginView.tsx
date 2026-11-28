import React, { useState } from 'react';
import { AlertCircle, Lock, Mail, ShieldCheck, User as UserIcon, UserCheck, UserPlus } from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest, setStoredToken } from '../api';
import { ROLE_LABELS, RoleType, User } from '../types';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ThemeToggle } from './ThemeToggle';

interface LoginViewProps {
  onSuccess: (user: User) => void;
}

const DEMO_ACCOUNTS: { role: RoleType; email: string; label: string; desc: string }[] = [
  { role: 'admin', email: 'admin@ilfa.ru', label: 'Админ', desc: 'Загрузка .xls, 360°, пользователи' },
  { role: 'operator', email: 'operator@ilfa.ru', label: 'Оператор', desc: 'Колл-центр, скрипты, статусы' },
  { role: 'director', email: 'director@ilfa.ru', label: 'Руководитель', desc: 'Полный доступ + ROI и финансы' },
];

export const LoginView: React.FC<LoginViewProps> = ({ onSuccess }) => {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('director@ilfa.ru');
  const [password, setPassword] = useState('ilfa2026');
  const [regRole, setRegRole] = useState<'operator' | 'director' | 'admin'>('operator');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const performLogin = async (loginEmail: string, loginPass: string) => {
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ access_token: string; user: User }>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email: loginEmail, password: loginPass }),
      });
      setStoredToken(res.access_token);
      toast.success(`Добро пожаловать, ${res.user.full_name}`);
      onSuccess(res.user);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Ошибка авторизации';
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  const performRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ access_token: string; user: User }>('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          full_name: fullName,
          email,
          password,
          role: regRole,
        }),
      });
      setStoredToken(res.access_token);
      toast.success(`Аккаунт ${res.user.full_name} зарегистрирован`);
      onSuccess(res.user);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Ошибка регистрации';
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (mode === 'login') {
      void performLogin(email, password);
    } else {
      void performRegister(e);
    }
  };

  return (
    <div className="min-h-screen bg-[var(--bg-app)] flex items-center justify-center p-6 relative">
      <div className="absolute top-5 right-5">
        <ThemeToggle />
      </div>
      <div className="w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-[var(--bg-surface)] border border-[var(--border-subtle)] shadow-lg mb-2">
            <svg width="30" height="30" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <defs>
                <linearGradient id="ilfa-login-grad" x1="2" y1="22" x2="22" y2="2" gradientUnits="userSpaceOnUse">
                  <stop offset="0%" stopColor="#2563EB" />
                  <stop offset="52%" stopColor="#FF2474" />
                  <stop offset="100%" stopColor="#FFC145" />
                </linearGradient>
              </defs>
              <path
                d="M9 3.5C9 2.67 9.67 2 10.5 2H13.5C14.33 2 15 2.67 15 3.5V9H20.5C21.33 9 22 9.67 22 10.5V13.5C22 14.33 21.33 15 20.5 15H15V20.5C15 21.33 14.33 22 13.5 22H10.5C9.67 22 9 21.33 9 20.5V15H3.5C2.67 15 2 14.33 2 13.5V10.5C2 9.67 2.67 9 3.5 9H9V3.5Z"
                fill="url(#ilfa-login-grad)"
              />
            </svg>
          </div>
          <h1 className="text-2xl font-bold tracking-tight gemini-text">IlfaSystem</h1>
        </div>

        <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-2xl p-6 shadow-2xl space-y-5">
          <Tabs
            value={mode}
            onValueChange={(v) => {
              setMode(v as 'login' | 'register');
              setError(null);
              if (v === 'register') {
                setEmail('');
                setPassword('');
              } else {
                setEmail('director@ilfa.ru');
                setPassword('ilfa2026');
              }
            }}
          >
            <TabsList className="w-full grid grid-cols-2 bg-[var(--bg-app)] border border-[var(--border-subtle)] h-9 p-1">
              <TabsTrigger
                value="login"
                className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white"
              >
                Вход
              </TabsTrigger>
              <TabsTrigger
                value="register"
                className="text-xs data-[state=active]:gemini-gradient data-[state=active]:text-white"
              >
                Регистрация
              </TabsTrigger>
            </TabsList>
          </Tabs>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div className="space-y-1.5">
                <Label htmlFor="reg-name" className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  ФИО
                </Label>
                <div className="relative">
                  <UserIcon size={16} strokeWidth={1.75} className="text-[var(--text-secondary)] absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <Input
                    id="reg-name"
                    type="text"
                    required
                    minLength={2}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="bg-[var(--bg-app)] border-[var(--border-subtle)] focus-visible:ring-[#4285F4] pl-10 h-10 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/60"
                    placeholder="Иванов Иван Иванович"
                  />
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <Label htmlFor="login-email" className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                Email
              </Label>
              <div className="relative">
                <Mail size={16} strokeWidth={1.75} className="text-[var(--text-secondary)] absolute left-3.5 top-1/2 -translate-y-1/2" />
                <Input
                  id="login-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="bg-[var(--bg-app)] border-[var(--border-subtle)] focus-visible:ring-[#4285F4] pl-10 h-10 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/60"
                  placeholder="name@ilfa.ru"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="login-password" className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                Пароль {mode === 'register' && '(мин. 6 символов)'}
              </Label>
              <div className="relative">
                <Lock size={16} strokeWidth={1.75} className="text-[var(--text-secondary)] absolute left-3.5 top-1/2 -translate-y-1/2" />
                <Input
                  id="login-password"
                  type="password"
                  required
                  minLength={mode === 'register' ? 6 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="bg-[var(--bg-app)] border-[var(--border-subtle)] focus-visible:ring-[#4285F4] pl-10 h-10 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/60"
                  placeholder="••••••••"
                />
              </div>
            </div>

            {mode === 'register' && (
              <div className="space-y-1.5">
                <Label className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Роль
                </Label>
                <Select value={regRole} onValueChange={(v) => setRegRole(v as typeof regRole)}>
                  <SelectTrigger className="bg-[var(--bg-app)] border-[var(--border-subtle)] h-10 text-sm text-[var(--text-primary)]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-primary)]">
                    <SelectItem value="operator">Оператор</SelectItem>
                    <SelectItem value="director">Руководитель</SelectItem>
                    <SelectItem value="admin">Администратор</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            )}

            {error && (
              <div className="flex items-center gap-2 text-xs text-[#F43F5E] bg-[#F43F5E]/10 border border-[#F43F5E]/30 rounded-xl px-3 py-2.5">
                <AlertCircle size={16} strokeWidth={1.75} className="shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <Button
              type="submit"
              disabled={loading}
              className="w-full h-10 gemini-gradient border-0 text-white font-medium text-sm gap-2"
            >
              {mode === 'login' ? (
                <>
                  <ShieldCheck size={16} strokeWidth={1.75} />
                  <span>{loading ? 'Вход в систему...' : 'Войти в систему'}</span>
                </>
              ) : (
                <>
                  <UserPlus size={16} strokeWidth={1.75} />
                  <span>{loading ? 'Регистрация...' : 'Создать аккаунт'}</span>
                </>
              )}
            </Button>
          </form>

          {mode === 'login' && (
            <div className="pt-4 border-t border-[var(--border-subtle)] space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Быстрый вход (Демо)
                </span>
                <span className="text-[11px] text-[var(--text-secondary)] font-mono">ilfa2026</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                {DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.role}
                    type="button"
                    disabled={loading}
                    onClick={() => {
                      setEmail(acc.email);
                      setPassword('ilfa2026');
                      void performLogin(acc.email, 'ilfa2026');
                    }}
                    className="text-left p-2.5 rounded-xl bg-[var(--bg-app)] hover:bg-[var(--bg-elevated)] border border-[var(--border-subtle)] hover:border-[var(--border-hover)] transition-all group"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-[var(--text-primary)] group-hover:text-[var(--icon-accent)] transition-colors">
                        {acc.label}
                      </span>
                      <UserCheck size={15} strokeWidth={1.75} className="text-[var(--text-secondary)] group-hover:text-[var(--icon-accent)]" />
                    </div>
                    <div className="text-[11px] text-[var(--text-secondary)] mt-0.5 truncate" title={ROLE_LABELS[acc.role]}>
                      {acc.desc}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
