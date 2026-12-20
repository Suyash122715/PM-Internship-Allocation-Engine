import React from 'react';

export type BadgeTone =
  | 'success'
  | 'warning'
  | 'danger'
  | 'info'
  | 'violet'
  | 'neutral';

interface BadgeProps {
  tone?: BadgeTone;
  children: React.ReactNode;
  dot?: boolean;
  className?: string;
}

export function Badge({ tone = 'neutral', children, dot = false, className = '' }: BadgeProps) {
  return (
    <span className={`pmis-badge pmis-badge-${tone} ${className}`.trim()}>
      {dot && <span className="pmis-badge-dot" aria-hidden="true" />}
      {children}
    </span>
  );
}

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'outline' | 'danger' | 'ghost' | 'violet';
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
  fullWidth?: boolean;
}

export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  fullWidth = false,
  className = '',
  disabled,
  children,
  type = 'button',
  ...rest
}: ButtonProps) {
  const legacyVariantClass =
    variant === 'primary'
      ? 'btn-primary'
      : variant === 'secondary'
        ? 'btn-secondary'
        : variant === 'outline'
          ? 'btn-outline'
          : variant === 'danger'
            ? 'btn-danger'
            : variant === 'violet'
              ? 'btn-violet'
              : 'btn-ghost';
  const sizeClass = size === 'sm' ? 'btn-small' : size === 'lg' ? 'btn-lg' : '';
  const widthClass = fullWidth ? 'btn-full' : '';
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`btn ${legacyVariantClass} ${sizeClass} ${widthClass} ${className}`.trim()}
      {...rest}
    >
      {children}
    </button>
  );
}

interface PageHeaderProps {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  badge?: React.ReactNode;
  breadcrumbs?: Array<{ label: string; onClick?: () => void }>;
  actions?: React.ReactNode;
}

export function PageHeader({
  title,
  subtitle,
  badge,
  breadcrumbs,
  actions,
}: PageHeaderProps) {
  return (
    <header className="pmis-page-header">
      <div className="pmis-page-header-main">
        {breadcrumbs && breadcrumbs.length > 0 && (
          <nav aria-label="Breadcrumb" className="pmis-breadcrumbs">
            {breadcrumbs.map((crumb, idx) => (
              <React.Fragment key={crumb.label}>
                {idx > 0 && <span aria-hidden="true">/</span>}
                {crumb.onClick ? (
                  <button type="button" className="pmis-crumb-btn" onClick={crumb.onClick}>
                    {crumb.label}
                  </button>
                ) : (
                  <span>{crumb.label}</span>
                )}
              </React.Fragment>
            ))}
          </nav>
        )}
        <div className="pmis-page-title-wrap">
          <h1 className="pmis-page-title">{title}</h1>
          {badge}
        </div>
        {subtitle && <p className="pmis-page-subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="pmis-page-actions">{actions}</div>}
    </header>
  );
}

interface KpiCardProps {
  label: React.ReactNode;
  value: React.ReactNode;
  meta?: React.ReactNode;
  tone?: 'navy' | 'blue' | 'violet' | 'success' | 'warning';
  icon?: React.ReactNode;
}

export function KpiCard({
  label,
  value,
  meta,
  tone = 'blue',
  icon,
}: KpiCardProps) {
  return (
    <div className={`pmis-kpi-card pmis-kpi-${tone}`}>
      <div className="pmis-kpi-top">
        <span className="pmis-kpi-label">{label}</span>
        {icon && <span className="pmis-kpi-icon">{icon}</span>}
      </div>
      <div className="pmis-kpi-value">{value}</div>
      {meta && <div className="pmis-kpi-meta">{meta}</div>}
    </div>
  );
}

interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="pmis-empty-state">
      {icon && <div className="pmis-empty-icon">{icon}</div>}
      <h3 className="pmis-empty-title">{title}</h3>
      <p className="pmis-empty-desc">{description}</p>
      {action && <div className="pmis-empty-action">{action}</div>}
    </div>
  );
}

export function SkeletonGrid({ count = 3 }: { count?: number }) {
  return (
    <div className="card-grid" aria-busy="true" aria-label="Loading content">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="pmis-skeleton-card">
          <div className="pmis-skeleton-line short" />
          <div className="pmis-skeleton-line tall" />
          <div className="pmis-skeleton-line" />
        </div>
      ))}
    </div>
  );
}

interface ProgressStepperProps {
  steps: Array<{
    id: string;
    label: string;
    description?: string;
    state: 'done' | 'active' | 'pending' | 'blocked';
  }>;
}

export function ProgressStepper({ steps }: ProgressStepperProps) {
  return (
    <ol className="pmis-stepper" aria-label="Progress steps">
      {steps.map((step, index) => (
        <li key={step.id} className={`pmis-step pmis-step-${step.state}`}>
          <div className="pmis-step-marker">
            <span>{step.state === 'done' ? '✓' : index + 1}</span>
          </div>
          <div className="pmis-step-body">
            <div className="pmis-step-label">{step.label}</div>
            {step.description && <div className="pmis-step-desc">{step.description}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}

interface TooltipProps {
  text: string;
  children: React.ReactNode;
}

export function Tooltip({ text, children }: TooltipProps) {
  return (
    <span className="pmis-tooltip-wrap" title={text} aria-label={text}>
      {children}
      <span className="pmis-tooltip-bubble" role="tooltip">
        {text}
      </span>
    </span>
  );
}

interface ModalProps {
  open: boolean;
  titleId: string;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  onClose: () => void;
  children: React.ReactNode;
}

export function Modal({
  open,
  titleId,
  title,
  subtitle,
  onClose,
  children,
}: ModalProps) {
  if (!open) return null;
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby={titleId}>
      <div className="modal-card pmis-modal-elevated">
        <div className="pmis-modal-header">
          <div>
            <h3 id={titleId} className="pmis-modal-title">{title}</h3>
            {subtitle && <div className="muted">{subtitle}</div>}
          </div>
          <button
            type="button"
            className="btn btn-outline btn-small"
            onClick={onClose}
            aria-label="Close modal"
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
