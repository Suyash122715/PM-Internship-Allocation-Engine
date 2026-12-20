import React from 'react';
import { BrandMarkIcon, CheckCircleIcon, LockIcon } from './Icons';

interface AuthSplitShellProps {
  badgeText: string;
  asideTitle: string;
  asideSubtitle: string;
  highlights: Array<{ title: string; detail: string }>;
  wide?: boolean;
  topActions?: React.ReactNode;
  children: React.ReactNode;
}

export function AuthSplitShell({
  badgeText,
  asideTitle,
  asideSubtitle,
  highlights,
  wide = false,
  topActions,
  children,
}: AuthSplitShellProps) {
  return (
    <div className="auth-split-shell">
      <aside className="auth-visual-aside" aria-label="PMIS Security & Architecture Overview">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '2rem' }}>
            <BrandMarkIcon size={32} />
            <div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem', color: '#ffffff' }}>PMIS Engine</div>
              <div style={{ fontSize: '0.72rem', letterSpacing: '0.07em', textTransform: 'uppercase', color: '#a5b4fc' }}>
                {badgeText}
              </div>
            </div>
          </div>

          <h2 style={{ fontSize: '1.75rem', lineHeight: 1.2, margin: '0 0 0.75rem' }}>{asideTitle}</h2>
          <p style={{ color: '#cbd5e1', fontSize: '0.94rem', margin: 0, lineHeight: 1.6 }}>{asideSubtitle}</p>

          <div className="auth-aside-feature-list">
            {highlights.map((item) => (
              <div key={item.title} className="auth-aside-feature">
                <CheckCircleIcon size={17} className="shrink-0" />
                <div>
                  <strong style={{ color: '#ffffff', display: 'block', fontSize: '0.88rem' }}>{item.title}</strong>
                  <span>{item.detail}</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div
          style={{
            borderTop: '1px solid rgba(148, 163, 184, 0.18)',
            paddingTop: '1.1rem',
            fontSize: '0.78rem',
            color: '#94a3b8',
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
          }}
        >
          <LockIcon size={15} />
          <span>Credentials are verified server-side and never written to localStorage.</span>
        </div>
      </aside>

      <main className="auth-form-main">
        {topActions && <div className="auth-topbar">{topActions}</div>}
        <div className={`auth-form-card ${wide ? 'auth-form-card-wide' : ''}`}>{children}</div>
      </main>
    </div>
  );
}
