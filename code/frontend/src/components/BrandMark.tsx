import React from 'react';

/*
  Знак Ilfa One: резец с одним корнем читается как цифра «1»,
  линия десны — как улыбка. Цвета берутся из темы, поэтому знак
  сам инвертируется в тёмной теме и внутри «негатива».
*/
const TOOTH_ONE =
  'M15.2 15.6 23.6 10.3c2.9-1.8 6.4.2 6.4 3.6v8.6c0 5.4-1.3 10.7-2.6 15.3-.6 2.1-3.4 2.1-4 0-1.2-4.4-2.4-9.6-2.4-15v-5.3l-3.1 1.9c-2.4 1.5-4.9-1.4-2.7-3.8Z';
const GUM_SMILE = 'M16.5 22.6c4.6 3.6 11 3.6 15.5 0';

export const BrandMark: React.FC<{ size?: number; className?: string }> = ({ size = 36, className = '' }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 48 48"
    fill="none"
    aria-hidden="true"
    className={`shrink-0 ${className}`}
  >
    <rect width="48" height="48" rx="13" style={{ fill: 'var(--ink)' }} />
    <path d={TOOTH_ONE} style={{ fill: 'var(--ink-contrast)' }} />
    <path d={GUM_SMILE} strokeWidth="5.2" strokeLinecap="round" style={{ stroke: 'var(--ink)' }} />
    <path d={GUM_SMILE} strokeWidth="2.6" strokeLinecap="round" style={{ stroke: 'rgb(var(--c-brand))' }} />
  </svg>
);

/** Логотип целиком: знак + название. */
export const BrandLockup: React.FC<{ size?: number; subtitle?: string; className?: string }> = ({
  size = 34,
  subtitle = 'CRM сети клиник «Ильфа»',
  className = '',
}) => (
  <div className={`flex items-center gap-3 min-w-0 ${className}`}>
    <BrandMark size={size} />
    <div className="min-w-0 leading-[1.15]">
      <div translate="no" className="font-display font-semibold tracking-tight" style={{ fontSize: size * 0.5 }}>
        Ilfa One
      </div>
      {subtitle && <div className="text-[11px] text-[var(--text-secondary)] truncate">{subtitle}</div>}
    </div>
  </div>
);
