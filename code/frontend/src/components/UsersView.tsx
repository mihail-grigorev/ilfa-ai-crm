import React, { useEffect, useState } from 'react';
import { Edit3, Plus, ShieldCheck, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import { apiRequest } from '../api';
import { ROLE_LABELS, RoleType, User } from '../types';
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Switch } from '@/components/ui/switch';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';

interface UsersViewProps {
  currentUserId: string;
}

export const UsersView: React.FC<UsersViewProps> = ({ currentUserId }) => {
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);

  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<RoleType>('operator');
  const [creating, setCreating] = useState(false);

  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [editName, setEditName] = useState('');
  const [editEmail, setEditEmail] = useState('');
  const [editRole, setEditRole] = useState<RoleType>('operator');
  const [editPassword, setEditPassword] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);

  const loadUsers = async () => {
    setLoading(true);
    try {
      const data = await apiRequest<User[]>('/users');
      setUsers(data);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки пользователей');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadUsers();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    try {
      await apiRequest<User>('/users', {
        method: 'POST',
        body: JSON.stringify({ email, full_name: fullName, password, role }),
      });
      toast.success(`Пользователь ${fullName} создан`);
      setEmail('');
      setFullName('');
      setPassword('');
      setRole('operator');
      setModalOpen(false);
      await loadUsers();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания пользователя');
    } finally {
      setCreating(false);
    }
  };

  const openEditUser = (u: User) => {
    setEditingUser(u);
    setEditName(u.full_name);
    setEditEmail(u.email);
    setEditRole(u.role);
    setEditPassword('');
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingUser) return;
    setSavingEdit(true);
    try {
      const payload: Record<string, unknown> = {
        full_name: editName,
        email: editEmail,
        role: editRole,
      };
      if (editPassword.trim()) {
        payload.password = editPassword.trim();
      }
      await apiRequest<User>(`/users/${editingUser.id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      toast.success(`Аккаунт ${editName} обновлён`);
      setEditingUser(null);
      await loadUsers();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения пользователя');
    } finally {
      setSavingEdit(false);
    }
  };

  const toggleActive = async (u: User) => {
    try {
      await apiRequest(`/users/${u.id}/toggle`, { method: 'PATCH' });
      toast.success(
        u.is_active ? `Пользователь ${u.full_name} заблокирован` : `Пользователь ${u.full_name} активирован`
      );
      await loadUsers();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка смены статуса');
    }
  };

  const handleDeleteUser = async (u: User) => {
    if (!window.confirm(`Удалить пользователя ${u.full_name} (${u.email})?`)) return;
    try {
      await apiRequest(`/users/${u.id}`, { method: 'DELETE' });
      toast.info(`Пользователь ${u.full_name} удалён`);
      await loadUsers();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка удаления пользователя');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="page-title text-[var(--text-primary)]">
            Управление пользователями (RBAC)
          </h2>
          <p className="text-[15px] text-[var(--text-secondary)] mt-2">
            Создание, редактирование, блокировка и удаление учётных записей сотрудников
          </p>
        </div>

        <Button
          type="button"
          onClick={() => setModalOpen(true)}
          className="brand-fill border-0 font-medium text-xs gap-2 h-9"
        >
          <Plus size={16} strokeWidth={1.75} />
          <span>Добавить пользователя</span>
        </Button>
      </div>

      {/* Create User Dialog */}
      <Dialog open={modalOpen} onOpenChange={setModalOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Добавить пользователя</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              Новый сотрудник получит доступ согласно выбранной роли
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="user-name" className="text-xs text-[var(--text-secondary)]">
                ФИО сотрудника
              </Label>
              <Input
                id="user-name"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Иванова Анна Сергеевна"
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="user-email" className="text-xs text-[var(--text-secondary)]">
                Email
              </Label>
              <Input
                id="user-email"
                type="email"
                autoComplete="off"
                spellCheck={false}
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@ilfa.ru"
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label htmlFor="user-pass" className="text-xs text-[var(--text-secondary)]">
                  Пароль (мин. 6)
                </Label>
                <Input
                  id="user-pass"
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••"
                  className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="user-role" className="text-xs text-[var(--text-secondary)]">Роль</Label>
                <Select value={role} onValueChange={(v) => setRole(v as RoleType)}>
                  <SelectTrigger id="user-role" className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="admin">Администратор</SelectItem>
                    <SelectItem value="operator">Оператор колл-центра</SelectItem>
                    <SelectItem value="marketer">Маркетолог</SelectItem>
                    <SelectItem value="director">Руководитель</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setModalOpen(false)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
              >
                Отмена
              </Button>
              <Button
                type="submit"
                disabled={creating}
                className="brand-fill border-0 font-medium"
              >
                {creating ? 'Создание…' : 'Создать'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Edit User Dialog */}
      <Dialog open={Boolean(editingUser)} onOpenChange={(open) => !open && setEditingUser(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Редактировать пользователя</DialogTitle>
            <DialogDescription className="text-[var(--text-secondary)]">
              {editingUser?.email}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveEdit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="edit-user-name" className="text-xs text-[var(--text-secondary)]">
                ФИО
              </Label>
              <Input
                id="edit-user-name"
                type="text"
                required
                minLength={2}
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="edit-user-email" className="text-xs text-[var(--text-secondary)]">
                Email
              </Label>
              <Input
                id="edit-user-email"
                type="email"
                required
                value={editEmail}
                onChange={(e) => setEditEmail(e.target.value)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label htmlFor="edit-user-pass" className="text-xs text-[var(--text-secondary)]">
                  Новый пароль
                </Label>
                <Input
                  id="edit-user-pass"
                  type="password"
                  autoComplete="new-password"
                  minLength={6}
                  value={editPassword}
                  onChange={(e) => setEditPassword(e.target.value)}
                  placeholder="Не менять"
                  className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="edit-user-role" className="text-xs text-[var(--text-secondary)]">Роль</Label>
                <Select value={editRole} onValueChange={(v) => setEditRole(v as RoleType)}>
                  <SelectTrigger id="edit-user-role" className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-sm text-[var(--text-primary)]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="admin">Администратор</SelectItem>
                    <SelectItem value="operator">Оператор колл-центра</SelectItem>
                    <SelectItem value="marketer">Маркетолог</SelectItem>
                    <SelectItem value="director">Руководитель</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setEditingUser(null)}
                className="bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)]"
              >
                Отмена
              </Button>
              <Button
                type="submit"
                disabled={savingEdit}
                className="brand-fill border-0 font-medium"
              >
                {savingEdit ? 'Сохранение…' : 'Сохранить'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl overflow-hidden">
        <div className="max-h-[calc(100vh-15rem)] overflow-y-auto">
          <Table>
            <TableHeader className="sticky top-0 bg-[var(--bg-surface)] z-10">
              <TableRow className="border-[var(--border-subtle)] hover:bg-transparent">
                <TableHead className="text-[11px] text-[var(--text-secondary)]">Сотрудник</TableHead>
                <TableHead className="text-[11px] text-[var(--text-secondary)]">Email</TableHead>
                <TableHead className="text-[11px] text-[var(--text-secondary)]">Роль</TableHead>
                <TableHead className="text-[11px] text-[var(--text-secondary)]">Статус</TableHead>
                <TableHead className="text-[11px] text-[var(--text-secondary)] text-right">Управление</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading ? (
                <TableRow className="border-[var(--border-subtle)] hover:bg-transparent">
                  <TableCell colSpan={5} className="py-8 text-center text-[var(--text-secondary)]">
                    Загрузка пользователей…
                  </TableCell>
                </TableRow>
              ) : users.length === 0 ? (
                <TableRow className="border-[var(--border-subtle)] hover:bg-transparent">
                  <TableCell colSpan={5} className="py-8 text-center text-[var(--text-secondary)]">
                    Пользователи не найдены
                  </TableCell>
                </TableRow>
              ) : (
                users.map((u) => (
                  <TableRow key={u.id} className="border-[var(--border-subtle)] hover:bg-[var(--bg-elevated)]/60">
                    <TableCell className="font-medium text-[var(--text-primary)]">
                      <div className="flex items-center gap-2">
                        <ShieldCheck size={16} strokeWidth={1.75} className="text-[var(--icon-accent)]" aria-hidden="true" />
                        <span>{u.full_name}</span>
                      </div>
                    </TableCell>
                    <TableCell className="text-[var(--text-secondary)] text-[13px]">{u.email}</TableCell>
                    <TableCell>
                      <Badge variant="outline" className="text-xs bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)]">
                        {ROLE_LABELS[u.role]}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant="outline"
                        className={`text-[11px] ${
                          u.is_active
                            ? 'bg-ok/10 text-ok border-ok/30'
                            : 'bg-danger/10 text-danger border-danger/30'
                        }`}
                      >
                        {u.is_active ? 'Активен' : 'Заблокирован'}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="inline-flex items-center justify-end gap-2">
                        <Switch
                          checked={u.is_active}
                          disabled={u.id === currentUserId}
                          onCheckedChange={() => void toggleActive(u)}
                          aria-label={u.is_active ? `Заблокировать ${u.full_name}` : `Активировать ${u.full_name}`}
                          className="data-[state=checked]:bg-ok"
                        />
                        <Button
                          type="button"
                          variant="outline"
                          size="icon"
                          onClick={() => openEditUser(u)}
                          title="Редактировать"
                          aria-label={`Редактировать ${u.full_name}`}
                          className="h-7 w-7 bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        >
                          <Edit3 size={13} strokeWidth={1.75} />
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          size="icon"
                          disabled={u.id === currentUserId}
                          onClick={() => void handleDeleteUser(u)}
                          title="Удалить"
                          aria-label={`Удалить ${u.full_name}`}
                          className="h-7 w-7 bg-danger/10 border-danger/30 text-danger hover:bg-danger/20"
                        >
                          <Trash2 size={13} strokeWidth={1.75} />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </div>
    </div>
  );
};
