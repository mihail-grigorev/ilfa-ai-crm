import React, { useEffect, useRef, useState } from 'react';
import { Moon, Sun } from 'lucide-react';

export function useThemeMode() {
  const [isDark, setIsDark] = useState<boolean>(() => {
    const saved = localStorage.getItem('ilfa_theme');
    return saved ? saved === 'dark' : true;
  });
  const firstRender = useRef(true);

  useEffect(() => {
    const root = document.documentElement;
    if (!firstRender.current) {
      root.classList.add('theme-transitioning');
    }
    firstRender.current = false;

    if (isDark) {
      root.classList.add('dark');
      localStorage.setItem('ilfa_theme', 'dark');
    } else {
      root.classList.remove('dark');
      localStorage.setItem('ilfa_theme', 'light');
    }

    const timer = window.setTimeout(() => {
      root.classList.remove('theme-transitioning');
    }, 400);

    return () => window.clearTimeout(timer);
  }, [isDark]);

  return { isDark, setIsDark };
}

export const ThemeToggle: React.FC = () => {
  const { isDark, setIsDark } = useThemeMode();

  return (
    <button
      type="button"
      role="switch"
      aria-checked={isDark}
      aria-label="Переключить тему"
      onClick={() => setIsDark(!isDark)}
      className={`relative inline-flex h-8 w-14 shrink-0 cursor-pointer items-center rounded-full border p-0.5 transition-colors duration-300 focus:outline-none ${
        isDark
          ? 'bg-[var(--bg-elevated)] border-[var(--border-subtle)]'
          : 'bg-[#E2E8F0] border-[#CBD5E1]'
      }`}
    >
      <span
        className={`flex h-6 w-6 items-center justify-center rounded-full shadow-md transition-transform duration-300 ${
          isDark
            ? 'translate-x-6 gemini-gradient text-white'
            : 'translate-x-0 bg-white text-[#F59E0B]'
        }`}
      >
        {isDark ? (
          <Moon size={13} strokeWidth={2} />
        ) : (
          <Sun size={13} strokeWidth={2} />
        )}
      </span>
    </button>
  );
};
