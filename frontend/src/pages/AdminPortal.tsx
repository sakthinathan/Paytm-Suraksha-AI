import { useCallback, useEffect, useState, type ReactNode } from 'react'
import {
  Activity,
  Bot,
  FileText,
  Home,
  LogOut,
  Package,
  ReceiptText,
  ScrollText,
  Settings,
  Sparkles,
  Store,
  Users,
} from 'lucide-react'
import {
  generateAdminAISummary,
  getAdminAIEvaluation,
  getAdminAIMonitoring,
  getAdminFeedbackSummary,
  getAdminAuditLogs,
  getAdminCatalogue,
  getAdminConsumers,
  getAdminInvoices,
  getAdminMerchants,
  getAdminOverview,
  getAdminQuotes,
  getAdminSettings,
} from '../services/api'
import type { AuthSession } from '../services/auth'
import type {
  AIEvaluationReport,
  AdminAIMonitoring,
  AdminFeedbackSummary,
  AdminAISummary,
  AdminAuditRow,
  AdminCatalogueRow,
  AdminConsumerRow,
  AdminInvoiceRow,
  AdminMerchantRow,
  AdminOverview,
  AdminQuoteRow,
  AdminSettings,
} from '../types/merchant'
import { navigate } from '../utils/router'
import { AccountMenu } from '../components/AccountMenu'
import { AccountSettingsView, HelpSupportView } from '../components/AccountSupportPages'
import {
  AppHeader,
  DemoDisclaimerBanner,
  ErrorState,
  LoadingState,
  MobileNavigation,
  PageHeader,
  SidebarNavigation,
  StatusBadge,
  SummaryCard,
} from '../components/ui'

type AdminView =
  | 'overview'
  | 'merchants'
  | 'consumers'
  | 'ai'
  | 'invoices'
  | 'catalogue'
  | 'quotes'
  | 'audit'
  | 'settings'
  | 'profile'
  | 'help'

export function AdminPortal({
  session,
  onLogout,
}: {
  session: AuthSession
  onLogout: () => void
}) {
  const [view, setView] = useState<AdminView>('overview')
  const [overview, setOverview] = useState<AdminOverview | null>(null)
  const [merchants, setMerchants] = useState<AdminMerchantRow[]>([])
  const [consumers, setConsumers] = useState<AdminConsumerRow[]>([])
  const [aiMon, setAiMon] = useState<AdminAIMonitoring | null>(null)
  const [invoices, setInvoices] = useState<AdminInvoiceRow[]>([])
  const [catalogue, setCatalogue] = useState<AdminCatalogueRow[]>([])
  const [quotes, setQuotes] = useState<AdminQuoteRow[]>([])
  const [audits, setAudits] = useState<AdminAuditRow[]>([])
  const [settings, setSettings] = useState<AdminSettings | null>(null)
  const [aiSummary, setAiSummary] = useState<AdminAISummary | null>(null)
  const [aiEval, setAiEval] = useState<AIEvaluationReport | null>(null)
  const [evalBusy, setEvalBusy] = useState(false)
  const [feedbackSummary, setFeedbackSummary] = useState<AdminFeedbackSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [summaryBusy, setSummaryBusy] = useState(false)
  const [error, setError] = useState('')
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [ov, m, c, ai, inv, cat, q, aud, set] = await Promise.all([
        getAdminOverview(session.accessToken),
        getAdminMerchants(session.accessToken),
        getAdminConsumers(session.accessToken),
        getAdminAIMonitoring(session.accessToken),
        getAdminInvoices(session.accessToken),
        getAdminCatalogue(session.accessToken),
        getAdminQuotes(session.accessToken),
        getAdminAuditLogs(session.accessToken),
        getAdminSettings(session.accessToken),
      ])
      setOverview(ov)
      setMerchants(m)
      setConsumers(c)
      setAiMon(ai)
      setInvoices(inv)
      setCatalogue(cat)
      setQuotes(q)
      setAudits(aud)
      setSettings(set)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load admin operations data.')
    } finally {
      setLoading(false)
    }
  }, [session.accessToken])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  async function handleGenerateSummary() {
    setSummaryBusy(true)
    setError('')
    try {
      setAiSummary(await generateAdminAISummary(session.accessToken))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not generate AI operational summary.')
    } finally {
      setSummaryBusy(false)
    }
  }

  const navItems: Array<{ id: AdminView; label: string; icon: ReactNode }> = [
    { id: 'overview', label: 'Admin Overview', icon: <Home size={18} /> },
    { id: 'merchants', label: 'Merchants', icon: <Store size={18} /> },
    { id: 'consumers', label: 'Consumers', icon: <Users size={18} /> },
    { id: 'ai', label: 'AI Monitoring', icon: <Bot size={18} /> },
    { id: 'invoices', label: 'Invoice Monitoring', icon: <FileText size={18} /> },
    { id: 'catalogue', label: 'Catalogue', icon: <Package size={18} /> },
    { id: 'quotes', label: 'Quote Monitoring', icon: <ReceiptText size={18} /> },
    { id: 'audit', label: 'Audit Logs', icon: <ScrollText size={18} /> },
    { id: 'settings', label: 'System Settings', icon: <Settings size={18} /> },
  ]

  return (
    <div className="app-shell">
      <SidebarNavigation mobileOpen={mobileMenuOpen} onCloseMobile={() => setMobileMenuOpen(false)}>
        <div className="sidebar-label">ADMIN PORTAL</div>
        {navItems.map(item => (
          <button
            key={item.id}
            type="button"
            className={`nav-item ${view === item.id ? 'active' : ''}`}
            onClick={() => {
              setView(item.id)
              setMobileMenuOpen(false)
            }}
          >
            <span className="nav-icon">{item.icon}</span>
            {item.label}
          </button>
        ))}

        <div className="sidebar-bottom">
          <button className="nav-item" type="button" onClick={() => navigate('/')}>
            ← Public Home
          </button>
          <button className="nav-item" type="button" onClick={onLogout}>
            <LogOut size={17} /> Sign out
          </button>
        </div>
      </SidebarNavigation>

      <main className="main-area">
        <AppHeader
          title={
            view === 'profile'
              ? 'Admin Profile'
              : view === 'help'
                ? 'Help & Support'
                : navItems.find(n => n.id === view)?.label ?? 'Admin Operations'
          }
          mobileMenuOpen={mobileMenuOpen}
          onOpenMenu={() => setMobileMenuOpen(true)}
          isLocal={session.isLocal}
          ownerInitial="A"
          notificationsOpen={notificationsOpen}
          onToggleNotifications={() => setNotificationsOpen(v => !v)}
          notificationContent={
            <div className="ui-notify-popover" role="region" aria-label="Admin security notice">
              <b>Admin RBAC Enforced</b>
              <p>Sensitive invoice contents and API secrets are never exposed in operational views.</p>
            </div>
          }
          accountMenu={
            <AccountMenu
              initials="A"
              displayName="Admin Operator"
              role="Admin"
              onViewProfile={() => setView('profile')}
              onSettings={() => setView('settings')}
              onHelp={() => setView('help')}
              onSignOut={onLogout}
            />
          }
        />

        <section className="dashboard-content account-content">
          <DemoDisclaimerBanner
            title="INTERNAL OPERATIONS · DEMO / SIMULATED INSURANCE PROTOTYPE"
            message="Admins monitor aggregated telemetry, AI health, and append-only audit logs. Admins cannot override underwriting, issue real policies, or view raw secrets."
          />

          {error ? <ErrorState message={error} actionLabel="Retry" onAction={() => void loadAll()} /> : null}
          {loading ? <LoadingState label="Loading admin operations dashboard…" /> : null}

          {!loading && view === 'overview' && overview ? (
            <div className="dashboard-stack">
              <PageHeader
                eyebrow="OPERATIONS OVERVIEW"
                title="Platform Health & Telemetry"
                subtitle={overview.metrics_note}
              >
                <div className="admin-action-bar">
                  <button type="button" className="btn-primary" disabled={summaryBusy} onClick={() => void handleGenerateSummary()}>
                    <Sparkles size={16} /> {summaryBusy ? 'Summarizing…' : 'Generate AI Operational Summary'}
                  </button>
                </div>

                <div className="overview-grid">
                  <SummaryCard icon={<Store size={18} />} label="Merchants" value={overview.counts.merchants} hint={`${overview.counts.synthetic_demo_merchants} synthetic demo`} />
                  <SummaryCard icon={<Users size={18} />} label="Consumers" value={overview.counts.consumers} hint="Phase 2 consumer accounts" />
                  <SummaryCard icon={<FileText size={18} />} label="Invoices" value={overview.counts.invoices} hint={`${overview.counts.failed_invoices} failed extractions`} />
                  <SummaryCard icon={<Activity size={18} />} label="AI Requests" value={overview.ai.request_count} hint={`${overview.ai.success_count} ok · ${overview.ai.failure_count} failed`} />
                  <SummaryCard icon={<ReceiptText size={18} />} label="Indicative Quotes" value={overview.counts.quotes} hint="Non-binding snapshots" />
                  <SummaryCard icon={<Package size={18} />} label="Simulated Policies" value={overview.counts.simulated_policies} hint="DEMO / NO REAL COVERAGE" />
                </div>

                {aiSummary ? (
                  <article className="panel-card">
                    <div className="panel-head">
                      <div>
                        <span className="eyebrow">AI OPERATIONAL SUMMARY</span>
                        <h3>Aggregated System Summary</h3>
                      </div>
                      <StatusBadge tone={aiSummary.is_simulated ? 'warning' : 'success'}>
                        {aiSummary.is_simulated ? 'SIMULATED AI' : 'Real AI'} · {aiSummary.model}
                      </StatusBadge>
                    </div>
                    <p>{aiSummary.operational_summary}</p>
                    <ul>
                      {aiSummary.key_observations.map(obs => (
                        <li key={obs}>{obs}</li>
                      ))}
                    </ul>
                    <p className="muted">{aiSummary.disclaimer}</p>
                  </article>
                ) : null}
              </PageHeader>
            </div>
          ) : null}

          {!loading && view === 'merchants' ? (
            <PageHeader eyebrow="MERCHANT MANAGEMENT" title="Merchant Accounts" subtitle="Privacy-safe summaries without raw invoice contents.">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Business</th>
                      <th>Type</th>
                      <th>Location</th>
                      <th>Active Consents</th>
                      <th>Invoices</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {merchants.map(r => (
                      <tr key={r.id}>
                        <td>{r.business_name}</td>
                        <td>{r.business_type}</td>
                        <td>{r.city}, {r.state}</td>
                        <td>{r.active_consents}</td>
                        <td>{r.invoice_count}</td>
                        <td><StatusBadge tone="success">{r.status}</StatusBadge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'consumers' ? (
            <PageHeader eyebrow="CONSUMER MANAGEMENT" title="Consumer Accounts (Phase 2)" subtitle="Limited profile metadata and consent counts.">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>City</th>
                      <th>Language</th>
                      <th>Active Consents</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {consumers.map(r => (
                      <tr key={r.id}>
                        <td>{r.id.slice(0, 8)}</td>
                        <td>{r.city}</td>
                        <td>{r.preferred_language}</td>
                        <td>{r.active_consents}</td>
                        <td><StatusBadge tone="info">{r.status}</StatusBadge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'ai' && aiMon ? (
            <PageHeader eyebrow="AI MONITORING" title="Provider Health & Telemetry" subtitle="Credentials and raw prompts are never exposed.">
              <div className="overview-grid">
                <SummaryCard icon={<Bot size={18} />} label="Provider" value={aiMon.provider} hint={`Model: ${aiMon.model}`} />
                <SummaryCard icon={<Activity size={18} />} label="Mode" value={aiMon.mode.toUpperCase()} hint={aiMon.status_label} />
                <SummaryCard icon={<Sparkles size={18} />} label="Avg Latency" value={`${aiMon.telemetry.avg_latency_ms} ms`} hint={`${aiMon.telemetry.success_count} successes`} />
              </div>
              <p className="muted">{aiMon.reason}</p>
              <div className="admin-action-bar" style={{ marginTop: 12 }}>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={evalBusy}
                  onClick={() => {
                    setEvalBusy(true)
                    getAdminAIEvaluation(session.accessToken)
                      .then(setAiEval)
                      .catch(err => setError(err instanceof Error ? err.message : 'Evaluation failed.'))
                      .finally(() => setEvalBusy(false))
                    void getAdminFeedbackSummary(session.accessToken)
                      .then(setFeedbackSummary)
                      .catch(() => {})
                  }}
                >
                  <Sparkles size={16} /> {evalBusy ? 'Running evaluation…' : 'Run Synthetic AI Evaluation'}
                </button>
              </div>
              {aiEval && (
                <article className="panel-card" style={{ marginTop: 12 }}>
                  <div className="panel-head">
                    <div>
                      <span className="eyebrow">SYNTHETIC EVALUATION · {aiEval.evaluation_dataset}</span>
                      <h3>Measured Pass Rate: {aiEval.pass_rate_measured}</h3>
                    </div>
                    <StatusBadge tone={aiEval.failed_cases === 0 ? 'success' : 'warning'}>
                      {aiEval.passed_cases}/{aiEval.total_cases} PASSED
                    </StatusBadge>
                  </div>
                  <p className="muted">{aiEval.note}</p>
                  {aiEval.metrics && (
                    <p className="muted">
                      Schema validation: <b>{aiEval.metrics.schema_validation_pass_rate}</b> · Reconciliation:{' '}
                      <b>{aiEval.metrics.reconciliation_accuracy}</b> · Unsupported claims:{' '}
                      <b>{aiEval.metrics.unsupported_claim_rate}</b> · Latency: <b>{aiEval.metrics.latency_ms} ms</b> ·
                      Eval cost: <b>${aiEval.metrics.estimated_eval_cost_usd}</b>
                    </p>
                  )}
                  <ul>
                    {aiEval.cases.map(c => (
                      <li key={c.case_id}>
                        <b>{c.case_id}</b> — {c.name}: {c.passed ? 'PASS' : 'FAIL'}
                      </li>
                    ))}
                  </ul>
                </article>
              )}
              {feedbackSummary && (
                <article className="panel-card" style={{ marginTop: 12 }}>
                  <div className="panel-head">
                    <div>
                      <span className="eyebrow">MERCHANT DISCOVERY &amp; FEEDBACK</span>
                      <h3>Aggregated Feedback Summary</h3>
                    </div>
                    <StatusBadge tone="info">{feedbackSummary.total_submissions} submissions</StatusBadge>
                  </div>
                  <p>
                    Discovery surveys: <b>{feedbackSummary.discovery_surveys}</b> · Avg usefulness rating:{' '}
                    <b>{feedbackSummary.avg_usefulness_rating ?? 'N/A'}</b> · Irrelevant reports:{' '}
                    <b>{feedbackSummary.irrelevant_reports}</b>
                  </p>
                  <p className="muted">{feedbackSummary.note}</p>
                </article>
              )}
            </PageHeader>
          ) : null}

          {!loading && view === 'invoices' ? (
            <PageHeader eyebrow="INVOICE MONITORING" title="Extraction Statuses" subtitle="Full invoice contents and supplier PII are hidden by default.">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Invoice ID</th>
                      <th>Format</th>
                      <th>Status</th>
                      <th>Confirmed</th>
                      <th>Failure Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoices.map(r => (
                      <tr key={r.id}>
                        <td>{r.id.slice(0, 8)}</td>
                        <td>{r.content_type}</td>
                        <td><StatusBadge tone={r.extraction_status === 'FAILED' ? 'danger' : 'info'}>{r.extraction_status}</StatusBadge></td>
                        <td>{r.confirmed ? 'Yes' : 'No'}</td>
                        <td>{r.failure_reason ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'catalogue' ? (
            <PageHeader eyebrow="CATALOGUE" title="Illustrative Demo Products" subtitle="All products are illustrative hackathon concepts.">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Code</th>
                      <th>Name</th>
                      <th>Versions</th>
                      <th>Active</th>
                    </tr>
                  </thead>
                  <tbody>
                    {catalogue.map(r => (
                      <tr key={r.id}>
                        <td>{r.code}</td>
                        <td>{r.name}</td>
                        <td>{r.version_count}</td>
                        <td><StatusBadge tone={r.is_active ? 'success' : 'neutral'}>{r.is_active ? 'Active' : 'Inactive'}</StatusBadge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'quotes' ? (
            <PageHeader eyebrow="QUOTE MONITORING" title="Indicative Quote Snapshots" subtitle="All quotes are INDICATIVE / NON-BINDING.">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Quote ID</th>
                      <th>Eligibility</th>
                      <th>Indicative Premium</th>
                      <th>Rule Version</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {quotes.map(r => (
                      <tr key={r.id}>
                        <td>{r.id.slice(0, 8)}</td>
                        <td>{r.eligibility_status ?? '—'}</td>
                        <td>{r.indicative_premium ?? '—'}</td>
                        <td>{r.rule_version}</td>
                        <td><StatusBadge tone="warning">{r.status}</StatusBadge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'audit' ? (
            <PageHeader eyebrow="AUDIT LOGS" title="Append-Only Audit Trail" subtitle="Protected against UPDATE/DELETE by PostgreSQL & SQLite triggers.">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Source</th>
                      <th>Action</th>
                      <th>Entity</th>
                      <th>Timestamp</th>
                    </tr>
                  </thead>
                  <tbody>
                    {audits.map(r => (
                      <tr key={r.id}>
                        <td>{r.source}</td>
                        <td>{r.action}</td>
                        <td>{r.entity_type}</td>
                        <td>{new Date(r.created_at).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'settings' && settings ? (
            <PageHeader eyebrow="SYSTEM SETTINGS" title="Safe Operational Configuration" subtitle="No secrets or API keys are exposed in this view.">
              <section className="panel-card">
                <dl className="settings-dl">
                  <div><dt>Environment</dt><dd>{settings.app_env}</dd></div>
                  <div><dt>AI Mode</dt><dd>{settings.ai_mode}</dd></div>
                  <div><dt>AI Provider</dt><dd>{settings.ai_provider}</dd></div>
                  <div><dt>AI Available</dt><dd>{settings.ai_available ? 'Yes' : 'No'}</dd></div>
                  <div><dt>Storage Provider</dt><dd>{settings.invoice_storage_provider}</dd></div>
                  <div><dt>API Rate Limit</dt><dd>{settings.api_rate_limit_per_minute} / min</dd></div>
                  <div><dt>Secrets Exposed</dt><dd>False</dd></div>
                </dl>
              </section>
            </PageHeader>
          ) : null}

          {!loading && view === 'profile' ? (
            <PageHeader
              eyebrow="ADMIN PROFILE"
              title="Admin Account"
              subtitle="RBAC-protected internal operator summary. No secrets or sensitive PII are exposed."
            >
              <AccountSettingsView
                displayName="Admin Operator"
                role="Admin"
                isLocal={session.isLocal}
              />
            </PageHeader>
          ) : null}

          {!loading && view === 'help' ? (
            <PageHeader
              eyebrow="HELP & SUPPORT"
              title="Help & Support"
              subtitle="Operational guidance for the suraksh(AI) Admin Portal."
            >
              <HelpSupportView role="Admin" />
            </PageHeader>
          ) : null}
        </section>

        <MobileNavigation
          items={[
            { id: 'overview', label: 'Overview', icon: <Home size={17} />, active: view === 'overview', onClick: () => setView('overview') },
            { id: 'merchants', label: 'Merchants', icon: <Store size={17} />, active: view === 'merchants', onClick: () => setView('merchants') },
            { id: 'ai', label: 'AI Health', icon: <Bot size={17} />, active: view === 'ai', onClick: () => setView('ai') },
            { id: 'audit', label: 'Audit', icon: <ScrollText size={17} />, active: view === 'audit', onClick: () => setView('audit') },
          ]}
        />
      </main>
    </div>
  )
}
