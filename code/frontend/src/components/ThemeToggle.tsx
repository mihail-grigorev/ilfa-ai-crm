import React, { useSyncExternalStore } from 'react';
import { Moon, Sun } from 'lucide-react';

/*
  Единое хранилище темы: все компоненты (переключатели, тосты)
  видят одно и то же значение, а не держат собственный useState.
*/
const listeners = new Set<() => void>();

function readIsDark(): boolean {
  return document.documentElement.classList.contains('dark');
}

function applyTheme(dark: boolean) {
  const root = document.documentElement;
  root.classList.add('theme-transitioning');
  root.classList.toggle('dark', dark);
  localStorage.setItem('ilfa_theme', dark ? 'dark' : 'light');
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute('content', dark ? '#0B0B0B' : '#FFFFFF');
  window.setTimeout(() => root.classList.remove('theme-transitioning'), 350);
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useThemeMode() {
  const isDark = useSyncExternalStore(subscribe, readIsDark);
  return { isDark, setIsDark: applyTheme };
}

interface ThemeToggleProps {
  className?: string;
}

export const ThemeToggle: React.FC<ThemeToggleProps> = ({ className = '' }) => {
  const { isDark, setIsDark } = useThemeMode();

  const options = [
    { dark: false, label: 'Светлая', Icon: Sun },
    { dark: true, label: 'Тёмная', Icon: Moon },
  ];

  return (
    <div
      role="radiogroup"
      aria-label="Тема оформления"
      className={`relative inline-grid grid-cols-2 h-9 p-[3px] rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] ${className}`}
    >
      {/* Ползунок: перемещается под выбранный вариант */}
      <span
        aria-hidden="true"
        className="absolute top-[3px] bottom-[3px] left-[3px] w-[calc(50%-3px)] rounded-full transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)]"
        style={{ background: 'var(--ink)', transform: isDark ? 'translateX(100%)' : 'translateX(0)' }}
      />
      {options.map(({ dark, label, Icon }) => {
        const selected = isDark === dark;
        return (
          <button
            key={label}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => !selected && setIsDark(dark)}
            className="relative z-[1] inline-flex items-center justify-center gap-1.5 px-3 rounded-full text-[12.5px] font-medium transition-colors duration-300"
            style={{ color: selected ? 'var(--ink-contrast)' : 'var(--text-secondary)' }}
          >
            <Icon size={14} strokeWidth={2} aria-hidden="true" />
            <span>{label}</span>
          </button>
        );
      })}
    </div>
  );
};
