import React, { useEffect, useState } from 'react';
import { AlertCircle, ArrowLeft, RefreshCw } from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest, setStoredToken } from '../api';
import { RoleType, User } from '../types';
import { BrandLockup } from './BrandMark';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ThemeToggle } from './ThemeToggle';

interface LoginViewProps {
  onSuccess: (user: User) => void;
}

const DEMO_PASSWORD = 'ilfa2026';

const DEMO_ACCOUNTS: { role: RoleType; email: string; label: string; desc: string }[] = [
  { role: 'director', email: 'director@ilfa.ru', label: 'Руководитель', desc: 'Полный доступ, ROI и финансы' },
  { role: 'operator', email: 'operator@ilfa.ru', label: 'Оператор', desc: 'Колл-центр, скрипты, статусы' },
  { role: 'admin', email: 'admin@ilfa.ru', label: 'Администратор', desc: 'Загрузка .xls, база 360°, доступы' },
];

// Зубная формула FDI: верхняя челюсть справа налево
const UPPER_JAW = ['18', '17', '16', '15', '14', '13', '12', '11', '21', '22', '23', '24', '25', '26', '27', '28'];

const inputClass =
  'bg-[var(--bg-surface)] border-[var(--border-subtle)] h-11 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]/70';

export const LoginView: React.FC<LoginViewProps> = ({ onSuccess }) => {
  const [mode, setMode] = useState<'login' | 'register' | 'verify'>('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [registrationRole, setRegistrationRole] = useState<'operator' | 'admin'>('operator');
  const [adminInvite, setAdminInvite] = useState('');
  const [verifyEmailAddr, setVerifyEmailAddr] = useState('');
  const [verifyCode, setVerifyCode] = useState('');
  const [resendCooldown, setResendCooldown] = useState(0);
  const [loading, setLoading] = useState(false);
  const [demoRole, setDemoRole] = useState<RoleType | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setTimeout(() => setResendCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [resendCooldown]);

  const loginWith = async (loginEmail: string, loginPassword: string) => {
    const res = await apiRequest<{ access_token: string; user: User }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email: loginEmail, password: loginPassword }),
    });
    setStoredToken(res.access_token);
    toast.success(`Добро пожаловать, ${res.user.full_name}`);
    onSuccess(res.user);
  };

  const performLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await loginWith(email, password);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Ошибка авторизации';
      setError(msg);
      if (msg.toLowerCase().includes('подтвержд')) {
        setVerifyEmailAddr(email.trim().toLowerCase());
      }
    } finally {
      setLoading(false);
    }
  };

  const performDemoLogin = async (acc: (typeof DEMO_ACCOUNTS)[number]) => {
    setEmail(acc.email);
    setPassword(DEMO_PASSWORD);
    setError(null);
    setLoading(true);
    setDemoRole(acc.role);
    try {
      await loginWith(acc.email, DEMO_PASSWORD);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка авторизации');
    } finally {
      setLoading(false);
      setDemoRole(null);
    }
  };

  const performRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ message: string; email: string; requires_verification: boolean }>(
        '/auth/register',
        {
          method: 'POST',
          body: JSON.stringify({
            full_name: fullName,
            email,
            password,
            role: registrationRole,
            admin_invite: registrationRole === 'admin' ? adminInvite : undefined,
          }),
        }
      );
      setVerifyEmailAddr(res.email);
      setAdminInvite('');
      setVerifyCode('');
      setResendCooldown(60);
      setMode('verify');
      toast.success(res.message);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Ошибка регистрации';
      setError(message);
      if (message.toLowerCase().includes('подтверждение')) {
        setVerifyEmailAddr(email.trim().toLowerCase());
      }
    } finally {
      setLoading(false);
    }
  };

  const performVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ access_token: string; user: User }>('/auth/verify-email', {
        method: 'POST',
        body: JSON.stringify({ email: verifyEmailAddr, code: verifyCode.trim() }),
      });
      setStoredToken(res.access_token);
      toast.success(`Email подтверждён. Добро пожаловать, ${res.user.full_name}`);
      onSuccess(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка подтверждения кода');
    } finally {
      setLoading(false);
    }
  };

  const handleResendCode = async () => {
    if (resendCooldown > 0 || !verifyEmailAddr) return;
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ message: string }>('/auth/resend-code', {
        method: 'POST',
        body: JSON.stringify({ email: verifyEmailAddr }),
      });
      setResendCooldown(60);
      toast.success(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка повторной отправки');
    } finally {
      setLoading(false);
    }
  };

  const errorBox = error && (
    <div
      role="alert"
      className="flex items-start gap-2 text-[13px] text-danger bg-danger/10 border border-danger/25 rounded-md px-3 py-2.5"
    >
      <AlertCircle size={16} strokeWidth={1.75} className="shrink-0 mt-px" aria-hidden="true" />
      <span>{error}</span>
    </div>
  );

  return (
    <div className="relative min-h-screen grid lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div aria-hidden="true" className="ambient" />
      {/* Левая панель: о чём продукт */}
      <section className="arena-hero dusty-photo on-photo hidden lg:flex m-3 !min-h-0">
        <img
          src={`${import.meta.env.BASE_URL}photos/clinic.jpg`}
          alt=""
          width={640}
          height={640}
        />
        <div className="arena-scrim" aria-hidden="true" />
        <div className="arena-content flex-1 justify-between p-10 xl:p-12">
          <BrandLockup size={40} subtitle="CRM сети стоматологических клиник «Ильфа»" />

          <div className="space-y-6">
            <h2 className="page-title !text-[clamp(2rem,3.3vw,3.1rem)]">
              Маркетинг, который помнит каждого пациента
            </h2>
            <p className="text-[15px] leading-relaxed text-white/85 max-w-[46ch]">
              Карточки визитов из МИС собираются в профиль 360°: история лечения, LTV, сегмент.
              Сервис предлагает каждому повод вернуться, и предложение звучит как забота, а не как реклама.
            </p>
            <div aria-hidden="true" className="arena-fact !inline-flex gap-4 font-display text-[11px] tabular-nums">
              {UPPER_JAW.map((t, i) => (
                <span key={t} className={i === 7 ? 'mr-2' : ''} style={t === '16' ? { opacity: 1 } : { opacity: 0.6 }}>
                  {t}
                </span>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Правая панель: вход */}
      <section className="relative flex items-center justify-center p-6 sm:p-10">
        <div className="glass glass-thin absolute inset-3 lg:left-0 rounded-[1.75rem]" aria-hidden="true" />
        <div className="absolute top-5 right-5">
          <ThemeToggle />
        </div>

        <div className="relative w-full max-w-[26rem] space-y-7">
          <BrandLockup size={36} className="lg:hidden" />

          {mode !== 'verify' ? (
            <>
              <div className="space-y-1.5">
                <h1 className="font-display text-2xl font-medium tracking-tight">
                  {mode === 'login' ? 'Вход для сотрудников' : 'Новый сотрудник'}
                </h1>
                <p className="text-sm text-[var(--text-secondary)]">
                  {mode === 'login'
                    ? 'Используйте рабочую почту клиники.'
                    : 'После регистрации придёт код подтверждения на почту.'}
                </p>
              </div>

              <Tabs
                value={mode}
                onValueChange={(v) => {
                  setMode(v as 'login' | 'register');
                  setError(null);
                }}
              >
                <TabsList className="w-full grid grid-cols-2 bg-[var(--bg-elevated)] h-10 p-1">
                  <TabsTrigger
                    value="login"
                    className="text-[13px]"
                  >
                    Вход
                  </TabsTrigger>
                  <TabsTrigger
                    value="register"
                    className="text-[13px]"
                  >
                    Регистрация
                  </TabsTrigger>
                </TabsList>
              </Tabs>

              <form onSubmit={mode === 'login' ? performLogin : performRegister} className="space-y-4" noValidate={false}>
                {mode === 'register' && (
                  <div className="space-y-1.5">
                    <Label htmlFor="reg-name" className="text-[13px] text-[var(--text-secondary)]">
                      ФИО
                    </Label>
                    <Input
                      id="reg-name"
                      name="name"
                      autoComplete="name"
                      type="text"
                      required
                      minLength={2}
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className={inputClass}
                      placeholder="Иванов Иван Иванович"
                    />
                  </div>
                )}

                <div className="space-y-1.5">
                  <Label htmlFor="login-email" className="text-[13px] text-[var(--text-secondary)]">
                    Email
                  </Label>
                  <Input
                    id="login-email"
                    name="email"
                    type="email"
                    autoComplete={mode === 'login' ? 'username' : 'email'}
                    spellCheck={false}
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className={inputClass}
                    placeholder="name@ilfa.ru"
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="login-password" className="text-[13px] text-[var(--text-secondary)]">
                    Пароль{mode === 'register' && ', минимум 6 символов'}
                  </Label>
                  <Input
                    id="login-password"
                    name="password"
                    type="password"
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    required
                    minLength={mode === 'register' ? 6 : 1}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className={inputClass}
                  />
                </div>

                {mode === 'register' && (
                  <div className="space-y-3">
                    <div className="space-y-1.5">
                      <Label htmlFor="reg-role" className="text-[13px] text-[var(--text-secondary)]">
                        Роль
                      </Label>
                      <select
                        id="reg-role"
                        className={`w-full rounded-md border px-3 ${inputClass}`}
                        value={registrationRole}
                        onChange={(e) => {
                          setRegistrationRole(e.target.value === 'admin' ? 'admin' : 'operator');
                          setAdminInvite('');
                          setError(null);
                        }}
                      >
                        <option value="operator">Оператор</option>
                        <option value="admin">Администратор</option>
                      </select>
                    </div>
                    {registrationRole === 'admin' && (
                      <div className="space-y-1.5">
                        <Label htmlFor="reg-admin-invite" className="text-[13px] text-[var(--text-secondary)]">
                          Код приглашения администратора
                        </Label>
                        <Input
                          id="reg-admin-invite"
                          type="password"
                          autoComplete="off"
                          maxLength={128}
                          required
                          value={adminInvite}
                          onChange={(e) => setAdminInvite(e.target.value)}
                          className={inputClass}
                        />
                      </div>
                    )}
                  </div>
                )}
                {errorBox}
                {error?.toLowerCase().includes('подтвержд') && verifyEmailAddr && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setError(null);
                      setMode('verify');
                    }}
                    className="w-full bg-[var(--bg-surface)] border-[var(--border-subtle)] text-xs text-[var(--icon-accent)]"
                  >
                    Ввести код подтверждения email
                  </Button>
                )}

                <Button type="submit" disabled={loading} className="w-full h-11 brand-fill border-0 font-medium text-sm">
                  {mode === 'login'
                    ? loading && !demoRole
                      ? 'Вход…'
                      : 'Войти'
                    : loading
                    ? 'Регистрация…'
                    : 'Создать аккаунт'}
                </Button>
              </form>

              {mode === 'login' && (
                <div className="space-y-3 pt-1">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="text-[13px] font-medium text-[var(--text-primary)]">Демо-доступ по ролям</span>
                    <span className="text-xs text-[var(--text-secondary)]">
                      пароль <span translate="no" className="font-medium text-[var(--text-primary)]">{DEMO_PASSWORD}</span>
                    </span>
                  </div>
                  <div className="ledger ledger-links grid grid-cols-1 sm:grid-cols-3">
                    {DEMO_ACCOUNTS.map((acc) => (
                      <button
                        key={acc.role}
                        type="button"
                        disabled={loading}
                        onClick={() => void performDemoLogin(acc)}
                        className="text-left disabled:opacity-60 transition-colors focus-visible:outline-offset-[-2px]"
                      >
                        <div className="text-[13px] font-medium text-[var(--text-primary)]">
                          {demoRole === acc.role ? 'Вход…' : acc.label}
                        </div>
                        <div className="!font-sans !text-[11.5px] !tracking-normal !whitespace-normal leading-snug text-[var(--text-secondary)] !mt-1">{acc.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : (
            <form onSubmit={performVerify} className="space-y-5">
              <div className="space-y-1.5">
                <h1 className="font-display text-2xl font-medium tracking-tight">Подтверждение email</h1>
                <p className="text-sm text-[var(--text-secondary)]">
                  Введите 6-значный код из письма на{' '}
                  <span className="text-[var(--text-primary)] font-medium">{verifyEmailAddr}</span>
                </p>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="verify-code" className="text-[13px] text-[var(--text-secondary)]">
                  Код из письма
                </Label>
                <Input
                  id="verify-code"
                  name="one-time-code"
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  spellCheck={false}
                  type="text"
                  required
                  minLength={6}
                  maxLength={6}
                  value={verifyCode}
                  onChange={(e) => setVerifyCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  className={`${inputClass} h-12 text-center text-xl tracking-[0.4em] tabular-nums`}
                  placeholder="000000"
                />
              </div>

              {errorBox}

              <Button
                type="submit"
                disabled={loading || verifyCode.length !== 6}
                className="w-full h-11 brand-fill border-0 font-medium text-sm"
              >
                {loading ? 'Проверка…' : 'Подтвердить и войти'}
              </Button>

              <div className="flex items-center justify-between gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setError(null);
                    setMode('login');
                  }}
                  className="text-xs text-[var(--text-secondary)] gap-1 px-2"
                >
                  <ArrowLeft size={14} strokeWidth={1.75} aria-hidden="true" />
                  <span>Назад ко входу</span>
                </Button>

                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={loading || resendCooldown > 0}
                  onClick={() => void handleResendCode()}
                  className="text-xs bg-[var(--bg-surface)] border-[var(--border-subtle)] text-[var(--text-primary)] gap-1.5"
                >
                  <RefreshCw size={13} strokeWidth={1.75} aria-hidden="true" />
                  <span>{resendCooldown > 0 ? `Отправить снова через ${resendCooldown} с` : 'Отправить код снова'}</span>
                </Button>
              </div>
            </form>
          )}
        </div>
      </section>
    </div>
  );
};
