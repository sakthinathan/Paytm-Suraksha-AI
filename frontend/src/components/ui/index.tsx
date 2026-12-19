import { useState, type ReactNode } from 'react'
import { AlertTriangle, Bell, CheckCircle2, Info, Loader2, Menu, ShieldCheck, UploadCloud, X } from 'lucide-react'

export type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger'

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="brand">
      <div className="brand-mark" aria-hidden="true">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" role="img" aria-hidden="true">
          <path
            d="M12 2.5L20 5.7V11.8C20 16.9 16.6 21.2 12 22.7C7.4 21.2 4 16.9 4 11.8V5.7L12 2.5Z"
            stroke="#00baf2"
            strokeWidth="2"
            strokeLinejoin="round"
          />
          <path
            d="M9 12.2L11.1 14.3L15.3 9.9"
            stroke="#ffffff"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>
      <div>
        <b className="brand-wordmark">
          <span className="brand-suraksh">suraksh</span>
          <span className="brand-ai">(AI)</span>
        </b>
        {!compact ? <small>HACKATHON PROTOTYPE · DATA NOVA</small> : null}
      </div>
    </div>
  )
}

export const BrandMark = BrandLogo

export function AIStatusIndicator({
  available,
  mode,
  provider,
  model,
}: {
  available: boolean
  mode: string
  provider?: string
  model?: string
}) {
  const simulated = mode === 'simulated'
  const tone: BadgeTone = !available ? 'danger' : simulated ? 'warning' : 'success'
  const label = !available
    ? 'AI Unavailable'
    : simulated
      ? 'SIMULATED AI'
      : `Real AI${model ? ` · ${model}` : provider ? ` · ${provider}` : ''}`
  return (
    <span className={`ui-badge ui-badge-${tone} ai-indicator-pill`} title={provider ? `Provider: ${provider}` : undefined}>
      <span className={`ai-dot ${available ? (simulated ? 'simulated' : 'online') : 'offline'}`} aria-hidden="true" />
      {label}
    </span>
  )
}

export function DemoDisclaimerBanner({
  title = 'DEMO / SIMULATED / NON-BINDING',
  message = 'suraksh(AI) is an independent hackathon prototype by Team DATA NOVA, not an official Paytm product. No real payments, premium collection, insurer integration, or policy issuance occurs.',
}: {
  title?: string
  message?: string
}) {
  return (
    <div className="ui-demo-banner" role="note">
      <AlertTriangle size={18} aria-hidden="true" />
      <div>
        <strong>{title}</strong>
        <p>{message}</p>
      </div>
    </div>
  )
}

export function StatusBadge({ tone = 'neutral', children }: { tone?: BadgeTone; children: ReactNode }) {
  return <span className={`ui-badge ui-badge-${tone}`}>{children}</span>
}

export function SummaryCard({
  icon,
  label,
  value,
  hint,
  actionLabel,
  onAction,
}: {
  icon: ReactNode
  label: string
  value: string | number
  hint: string
  actionLabel?: string
  onAction?: () => void
}) {
  return (
    <article className="overview-card">
      <span className="overview-icon" aria-hidden="true">
        {icon}
      </span>
      <small>{label}</small>
      <b>{value}</b>
      <p>{hint}</p>
      {actionLabel && onAction && (
        <button className="text-button grant-button" type="button" onClick={onAction}>
          {actionLabel} →
        </button>
      )}
    </article>
  )
}

export function ActionCard({
  eyebrow,
  title,
  description,
  actionLabel,
  onAction,
  icon,
}: {
  eyebrow: string
  title: string
  description: string
  actionLabel: string
  onAction: () => void
  icon?: ReactNode
}) {
  return (
    <section className="account-hero">
      <div>
        <span className="hero-tag">
          <ShieldCheck size={14} aria-hidden="true" /> {eyebrow}
        </span>
        <h2>{title}</h2>
        <p>{description}</p>
        <button className="hero-button" type="button" onClick={onAction}>
          {actionLabel} <span aria-hidden="true">→</span>
        </button>
      </div>
      {icon && (
        <div className="account-hero-icon" aria-hidden="true">
          {icon}
        </div>
      )}
    </section>
  )
}

export function EmptyState({
  icon,
  title,
  description,
  actionLabel,
  onAction,
}: {
  icon?: ReactNode
  title: string
  description?: string
  actionLabel?: string
  onAction?: () => void
}) {
  return (
    <div className="ui-empty-state">
      {icon && (
        <div className="ui-empty-icon" aria-hidden="true">
          {icon}
        </div>
      )}
      <b>{title}</b>
      {description && <p>{description}</p>}
      {actionLabel && onAction && (
        <button className="outline-button" type="button" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  )
}

export function LoadingState({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="ui-loading-state" role="status">
      <Loader2 size={18} className="ui-spin" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}

export function ErrorState({
  message,
  actionLabel,
  onAction,
}: {
  message: string
  actionLabel?: string
  onAction?: () => void
}) {
  return (
    <div className="ui-error-state" role="alert">
      <Info size={16} aria-hidden="true" />
      <div>
        <p>{message}</p>
        {actionLabel && onAction && (
          <button className="text-button" type="button" onClick={onAction}>
            {actionLabel} →
          </button>
        )}
      </div>
    </div>
  )
}

export function Timeline({
  items,
}: {
  items: Array<{ id: string; title: string; timestamp: string; badge?: string; detail?: string }>
}) {
  return (
    <ol className="ui-timeline">
      {items.map(item => (
        <li key={item.id} className="ui-timeline-item">
          <div className="ui-timeline-head">
            <b>{item.title}</b>
            <small>{item.timestamp}</small>
          </div>
          {item.badge && <StatusBadge tone="info">{item.badge}</StatusBadge>}
          {item.detail && <p>{item.detail}</p>}
        </li>
      ))}
    </ol>
  )
}

export function DataTable({ children }: { children: ReactNode }) {
  return <div className="ui-table-wrap">{children}</div>
}

export function PageHeader({
  eyebrow,
  title,
  subtitle,
  children,
}: {
  eyebrow: string
  title: string
  subtitle: string
  children: ReactNode
}) {
  return (
    <div className="page-section">
      <p className="date-label">{eyebrow}</p>
      <h1 className="page-title">{title}</h1>
      <p className="subtitle page-subtitle">{subtitle}</p>
      <div className="page-section-content">{children}</div>
    </div>
  )
}

export function AppHeader({
  title,
  mobileMenuOpen,
  onOpenMenu,
  isLocal,
  ownerInitial,
  notificationsOpen,
  onToggleNotifications,
  notificationContent,
  accountMenu,
}: {
  title: string
  mobileMenuOpen: boolean
  onOpenMenu: () => void
  isLocal: boolean
  ownerInitial: string
  notificationsOpen: boolean
  onToggleNotifications: () => void
  notificationContent?: ReactNode
  accountMenu?: ReactNode
}) {
  return (
    <header className="topbar">
      <div className="topbar-title">
        <button
          className="icon-button mobile-menu-toggle"
          type="button"
          aria-label="Open navigation"
          aria-expanded={mobileMenuOpen}
          onClick={onOpenMenu}
        >
          <Menu size={21} />
        </button>
        <span className="crumb">Account</span>
        <span className="crumb-slash">/</span>
        <b>{title}</b>
      </div>
      <div className="topbar-right">
        {isLocal && (
          <span className="demo-pill">
            <span /> Local development identity
          </span>
        )}
        <div className="ui-notify-wrap">
          <button
            className="icon-button"
            type="button"
            aria-label="Notifications"
            aria-expanded={notificationsOpen}
            onClick={onToggleNotifications}
          >
            <Bell size={18} />
          </button>
          {notificationsOpen && notificationContent}
        </div>
        {accountMenu ?? (
          <div className="avatar small" aria-hidden="true">
            {ownerInitial}
          </div>
        )}
      </div>
    </header>
  )
}

export function SidebarNavigation({
  mobileOpen,
  onCloseMobile,
  children,
}: {
  mobileOpen: boolean
  onCloseMobile: () => void
  children: ReactNode
}) {
  return (
    <>
      <button
        type="button"
        className={`mobile-nav-backdrop ${mobileOpen ? 'open' : ''}`}
        aria-label="Dismiss navigation backdrop"
        onClick={onCloseMobile}
      />
      <aside className={`sidebar ${mobileOpen ? 'mobile-open' : ''}`}>
        <div className="sidebar-mobile-head">
          <BrandMark />
          <button className="icon-button mobile-close" type="button" aria-label="Close navigation" onClick={onCloseMobile}>
            <X size={22} />
          </button>
        </div>
        <div className="sidebar-desktop-brand">
          <BrandMark />
        </div>
        {children}
      </aside>
    </>
  )
}

export function MobileNavigation({
  items,
}: {
  items: Array<{ id: string; label: string; icon: ReactNode; active: boolean; onClick: () => void }>
}) {
  return (
    <nav className="ui-mobile-bottom-nav" aria-label="Quick navigation">
      {items.map(item => (
        <button
          key={item.id}
          type="button"
          className={`ui-mobile-bottom-btn ${item.active ? 'active' : ''}`}
          onClick={item.onClick}
        >
          {item.icon}
          <span>{item.label}</span>
        </button>
      ))}
    </nav>
  )
}

export function ConfirmationDialog({
  open,
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
  onConfirm: () => void
  onCancel: () => void
}) {
  if (!open) return null
  return (
    <div className="ui-dialog-backdrop" role="dialog" aria-modal="true" aria-labelledby="ui-dialog-title">
      <div className="ui-dialog-card">
        <h3 id="ui-dialog-title">{title}</h3>
        <p>{message}</p>
        <div className="ui-dialog-actions">
          <button className="outline-button" type="button" onClick={onCancel}>
            {cancelLabel}
          </button>
          <button className="primary-button" type="button" onClick={onConfirm}>
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}

export function FileUpload({
  file,
  onFileChange,
  accept,
  label = 'Choose invoice',
  hint = 'Drag and drop or click to select PDF, JPEG or PNG (max 10 MB, 10 PDF pages).',
}: {
  file: File | null
  onFileChange: (file: File | null) => void
  accept: string
  label?: string
  hint?: string
}) {
  const [dragging, setDragging] = useState(false)
  return (
    <label
      className={`invoice-file-input${dragging ? ' is-dragging' : ''}`}
      onDragOver={event => { event.preventDefault(); setDragging(true) }}
      onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false) }}
      onDrop={event => {
        event.preventDefault()
        setDragging(false)
        const dropped = event.dataTransfer.files?.[0] ?? null
        if (dropped) onFileChange(dropped)
      }}
    >
      <UploadCloud size={22} aria-hidden="true" />
      <span className="ui-upload-title">{label}</span>
      <small>{hint}</small>
      <input
        aria-label={label}
        type="file"
        accept={accept}
        onChange={event => onFileChange(event.target.files?.[0] ?? null)}
      />
      {file && (
        <span className="ui-upload-picked">
          <CheckCircle2 size={14} aria-hidden="true" /> {file.name} ({(file.size / 1024 / 1024).toFixed(2)} MB)
        </span>
      )}
    </label>
  )
}
