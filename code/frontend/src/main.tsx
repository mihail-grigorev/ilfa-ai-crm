import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './index.css';

// Блик «лампы»: передаём координаты курсора элементу под ним,
// CSS рисует по ним светлое пятно (см. «Акрил и лампа» в index.css).
const LAMP_TARGETS = 'button, [role="tab"], .ledger > *, tbody tr';
document.addEventListener(
  'pointermove',
  (e) => {
    const el = (e.target as Element | null)?.closest?.(LAMP_TARGETS) as HTMLElement | null;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const x = e.clientX - r.left;
    const y = e.clientY - r.top;
    el.style.setProperty('--mx', `${x}px`);
    el.style.setProperty('--my', `${y}px`);
    // Наклон клавиши за курсором: сильнее у маленьких кнопок, мягче у широких
    if (el.matches('button, [role="tab"]')) {
      const nx = x / r.width - 0.5;
      const ny = y / r.height - 0.5;
      const maxY = Math.min(14, 1400 / Math.max(r.width, 1));
      el.style.setProperty('--rx', `${(-ny * 16).toFixed(2)}deg`);
      el.style.setProperty('--ry', `${(nx * maxY).toFixed(2)}deg`);
      el.style.setProperty('--sx', `${(-nx * 14).toFixed(1)}px`);
    }
  },
  { passive: true }
);

// Курсор ушёл с кнопки — клавиша выравнивается
document.addEventListener(
  'pointerout',
  (e) => {
    const el = (e.target as Element | null)?.closest?.('button, [role="tab"]') as HTMLElement | null;
    if (!el || el.contains(e.relatedTarget as Node | null)) return;
    el.style.removeProperty('--rx');
    el.style.removeProperty('--ry');
    el.style.removeProperty('--sx');
  },
  { passive: true }
);

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
