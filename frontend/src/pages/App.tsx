import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Bot, Clock3, CreditCard, FileText, LogOut, ShieldCheck, Sparkles, Store, UserRound } from 'lucide-react'
import { AccountMenu } from '../components/AccountMenu'
import { AccountSettingsView, HelpSupportView } from '../components/AccountSupportPages'
import { AIStatusCard } from '../components/AIStatusCard'
import { InsuranceInsightsCard } from '../components/InsuranceInsightsCard'
import { IntelligenceHub } from '../components/IntelligenceHub'
import { AuthScreen } from '../components/AuthScreen'
import { ConsentHistory } from '../components/ConsentHistory'
import { ConsentPreferences } from '../components/ConsentPreferences'
import { DemoWalkthrough } from '../components/DemoWalkthrough'
import { EventDetails, EventHistory, PaymentEventSimulator, RestockingHistory } from '../components/EventTools'
import { InsuranceWorkspace } from '../components/InsuranceTools'
import { InvoiceDetail, InvoiceHistory, InvoiceUploader } from '../components/InvoiceTools'
import { MerchantAssistant, type AssistantHistoryItem } from '../components/MerchantAssistant'
import { MerchantProfileForm } from '../components/MerchantProfileForm'
import { AdminPortal } from './AdminPortal'
import { ConsumerPortal } from './ConsumerPortal'
import { LandingPage } from './LandingPage'
import {
  ActionCard,
  AppHeader,
  BrandMark,
  DemoDisclaimerBanner,
  ErrorState,
  LoadingState,
  MobileNavigation,
  PageHeader,
  SidebarNavigation,
  StatusBadge,
  SummaryCard,
} from '../components/ui'
import {
  ApiError,
  assignAuthRole,
  createProfile,
  evaluateEvent,
  getAuthMe,
  getConsentHistory,
  getCurrentConsents,
  getEvent,
  getInvoice,
  getMyProfile,
  grantConsent,
  revokeConsent,
  updateProfile,
} from '../services/api'
import { createLocalSession, login, logout, register, restoreSession, supabase, watchSession, type AuthSession } from '../services/auth'
import type { ConsentRecord, ConsentType, CurrentConsent, Invoice, Merchant, MerchantCreate, MerchantUpdate, PaymentEvent, PortalRole, RiskEvent } from '../types/merchant'
import { navigate, usePathname } from '../utils/router'

type View =
  | 'overview'
  | 'profile'
  | 'consent'
  | 'history'
  | 'simulator'
  | 'events'
  | 'opportunities'
  | 'event-detail'
  | 'invoice-upload'
  | 'invoice-history'
  | 'invoice-detail'
  | 'intelligence'
  | 'insurance'
  | 'assistant'
  | 'settings'
  | 'help'

function rolePortalPath(role: PortalRole): string {
  if (role === 'CONSUMER') return '/consumer'
  if (role === 'ADMIN') return '/admin'
  return '/merchant'
}

const VIEW_PATHS: Partial<Record<View, string>> = {
  overview: '/merchant',
  profile: '/merchant/profile',
  consent: '/merchant/consent',
  history: '/merchant/history',
  simulator: '/merchant/simulator',
  events: '/merchant/events',
  opportunities: '/merchant/opportunities',
  'invoice-upload': '/merchant/invoice-upload',
  'invoice-history': '/merchant/invoice-history',
  insurance: '/merchant/insurance',
  assistant: '/merchant/assistant',
  settings: '/merchant/settings',
  help: '/merchant/help',
}

function viewFromPathname(pathname: string): View {
  const clean = pathname.replace(/\/+$/, '') || '/'
  if (!clean.startsWith('/merchant/')) return 'overview'
  const slug = clean.slice('/merchant/'.length)
  for (const [viewKey, pathValue] of Object.entries(VIEW_PATHS)) {
    if (pathValue === `/merchant/${slug}`) return viewKey as View
  }
  return 'overview'
}

export default function App() {
  const pathname = usePathname()
  const [session, setSession] = useState<AuthSession | null>(null)
  const [role, setRole] = useState<PortalRole>('MERCHANT')
  const [roleReady, setRoleReady] = useState(false)
  const [merchant, setMerchant] = useState<Merchant | null>(null)
  const [profileMissing, setProfileMissing] = useState(false)
  const [consents, setConsents] = useState<CurrentConsent[]>([])
  const [history, setHistory] = useState<ConsentRecord[]>([])
  const [view, setViewState] = useState<View>(() => viewFromPathname(pathname))
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedEvent, setSelectedEvent] = useState<PaymentEvent | null>(null)
  const [selectedRisk, setSelectedRisk] = useState<RiskEvent | null>(null)
  const [selectedInvoice, setSelectedInvoice] = useState<Invoice | null>(null)
  const [assistantHistory, setAssistantHistory] = useState<AssistantHistoryItem[]>([])
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const loadedUserIdRef = useRef<string | null>(null)
  const roleReadyRef = useRef(false)
  const consentsLoadedForRef = useRef<string | null>(null)
  const authSeqRef = useRef(0)

  const setView = useCallback((nextView: View) => {
    setViewState(nextView)
    const targetPath = VIEW_PATHS[nextView]
    if (targetPath && window.location.pathname !== targetPath) {
      navigate(targetPath)
    }
  }, [])

  // Keep view synced with browser Back/Forward navigation on /merchant/* routes
  const lastPathnameRef = useRef(pathname)
  useEffect(() => {
    if (lastPathnameRef.current === pathname) return
    lastPathnameRef.current = pathname
    if (!pathname.startsWith('/merchant')) return
    setViewState(viewFromPathname(pathname))
  }, [pathname])

  const applySession = useCallback((next: AuthSession | null, event?: string) => {
    setSession(prev => {
      if (event === 'SIGNED_OUT') {
        return null
      }
      // Guard against transient empty emissions when a session is already active.
      if (!next && prev && event && event !== 'SIGNED_OUT') {
        return prev
      }
      if (prev === next) return prev
      if (prev && next && prev.accessToken === next.accessToken && prev.userId === next.userId) {
        return prev
      }
      return next
    })
  }, [])

  useEffect(() => {
    let active = true
    restoreSession()
      .then(value => {
        if (active) applySession(value, 'INITIAL_SESSION')
      })
      .catch(reason => setError(reason instanceof Error ? reason.message : 'Could not restore sign in.'))
      .finally(() => {
        if (active) setLoading(false)
      })
    return watchSession((value, event) => {
      if (active) applySession(value, event)
    })
  }, [applySession])

  const loadProfile = useCallback(async (current: AuthSession, seq?: number) => {
    setError('')
    try {
      const result = await getMyProfile(current.accessToken)
      if (seq !== undefined && seq !== authSeqRef.current) return
      setMerchant(result)
      setProfileMissing(false)
    } catch (reason) {
      if (seq !== undefined && seq !== authSeqRef.current) return
      if (reason instanceof ApiError && reason.status === 404) {
        setMerchant(null)
        setProfileMissing(true)
      } else if (reason instanceof ApiError && reason.status === 401) {
        loadedUserIdRef.current = null
        roleReadyRef.current = false
        void logout(current.isLocal)
        setSession(null)
        setError('Your sign-in expired. Please sign in again.')
      } else {
        setError(reason instanceof Error ? reason.message : 'Could not load your merchant profile.')
      }
    }
  }, [])

  useEffect(() => {
    if (!session) {
      authSeqRef.current += 1
      loadedUserIdRef.current = null
      roleReadyRef.current = false
      consentsLoadedForRef.current = null
      setMerchant(null)
      setConsents([])
      setHistory([])
      setAssistantHistory([])
      setProfileMissing(false)
      setRoleReady(false)
      return
    }
    // Preserve loaded portal state across token refreshes & tab visibility events for the same user.
    if (loadedUserIdRef.current === session.userId && roleReadyRef.current) {
      return
    }
    const seq = ++authSeqRef.current
    loadedUserIdRef.current = session.userId
    let active = true
    setMerchant(null)
    setConsents([])
    setHistory([])
    setProfileMissing(false)
    setRoleReady(false)
    getAuthMe(session.accessToken)
      .then(me => {
        if (!active || seq !== authSeqRef.current) return
        setRole(me.role)
        roleReadyRef.current = true
        setRoleReady(true)
        if (me.role === 'MERCHANT') void loadProfile(session, seq)
      })
      .catch(reason => {
        if (!active || seq !== authSeqRef.current) return
        if (reason instanceof ApiError && reason.status === 401) {
          loadedUserIdRef.current = null
          roleReadyRef.current = false
          void logout(session.isLocal)
          setSession(null)
          setError('Your session has expired. Please sign in again.')
          setRoleReady(true)
          return
        }
        const fallbackRole = session.role ?? 'MERCHANT'
        setRole(fallbackRole)
        roleReadyRef.current = true
        setRoleReady(true)
        if (fallbackRole === 'MERCHANT') void loadProfile(session, seq)
      })
    return () => {
      active = false
      // If unmounted before initial role resolution finished (e.g. StrictMode), allow retry cleanly.
      if (!roleReadyRef.current) {
        loadedUserIdRef.current = null
      }
    }
  }, [session, loadProfile])

  useEffect(() => {
    if (session && roleReady && (pathname === '/login' || pathname === '/register')) {
      navigate(rolePortalPath(role), true)
    }
  }, [session, roleReady, role, pathname])

  const refreshConsents = useCallback(async () => {
    if (!session) return
    const values = await getCurrentConsents(session.accessToken)
    setConsents(values)
    consentsLoadedForRef.current = session.userId
  }, [session])

  useEffect(() => {
    if (
      session &&
      merchant &&
      consentsLoadedForRef.current !== session.userId &&
      (view === 'consent' || view === 'overview' || view === 'profile')
    ) {
      void refreshConsents().catch(reason => setError(reason.message))
    }
  }, [session, merchant, view, refreshConsents])

  useEffect(() => {
    if (session && merchant && view === 'history') {
      void getConsentHistory(session.accessToken).then(setHistory).catch(reason => setError(reason.message))
    }
  }, [session, merchant, view])

  useEffect(() => {
    setMobileMenuOpen(false)
    setNotificationsOpen(false)
  }, [view])

  async function saveProfile(payload: MerchantCreate | MerchantUpdate) {
    if (!session) return
    if (profileMissing) {
      await createProfile(session.accessToken, payload as MerchantCreate)
      setProfileMissing(false)
    } else {
      await updateProfile(session.accessToken, payload as MerchantUpdate)
    }
    await loadProfile(session)
    setView('overview')
  }

  async function handleGrant(type: ConsentType) {
    if (!session) return
    await grantConsent(session.accessToken, type)
    await refreshConsents()
  }

  async function handleRevoke(id: string) {
    if (!session) return
    await revokeConsent(session.accessToken, id)
    await refreshConsents()
  }

  async function handleLogout() {
    await logout(session?.isLocal)
    setSession(null)
    setMerchant(null)
    setView('overview')
    navigate('/')
  }

  async function handleRegisterWithRole(
    email: string,
    password: string,
    selectedRole: Extract<PortalRole, 'MERCHANT' | 'CONSUMER'>,
  ): Promise<AuthSession> {
    const newSession = await register(email, password)
    await assignAuthRole(newSession.accessToken, selectedRole)
    return { ...newSession, role: selectedRole }
  }

  function handleAuthenticated(newSession: AuthSession) {
    applySession(newSession, 'SIGNED_IN')
    const targetRole = newSession.role ?? 'MERCHANT'
    setRole(targetRole)
    navigate(rolePortalPath(targetRole))
  }

  if (loading || (session && !roleReady)) {
    return (
      <main className="loading-screen">
        <LoadingState label="Loading secure session…" />
      </main>
    )
  }

  if (pathname === '/' || pathname === '') {
    return <LandingPage isAuthenticated={Boolean(session)} portalPath={rolePortalPath(role)} />
  }

  if (pathname === '/login' || pathname === '/register') {
    if (session) {
      return (
        <main className="loading-screen">
          <LoadingState label="Redirecting to your portal…" />
        </main>
      )
    }
    return (
      <AuthScreen
        initialMode={pathname === '/register' ? 'register' : 'login'}
        supabaseAvailable={Boolean(supabase)}
        devAuthEnabled={import.meta.env.VITE_DEV_AUTH_ENABLED === 'true'}
        onLogin={login}
        onRegister={handleRegisterWithRole}
        onDevLogin={createLocalSession}
        onAuthenticated={handleAuthenticated}
      />
    )
  }

  if (!session) {
    return (
      <AuthScreen
        initialMode="login"
        supabaseAvailable={Boolean(supabase)}
        devAuthEnabled={import.meta.env.VITE_DEV_AUTH_ENABLED === 'true'}
        onLogin={login}
        onRegister={handleRegisterWithRole}
        onDevLogin={createLocalSession}
        onAuthenticated={handleAuthenticated}
      />
    )
  }

  if (pathname.startsWith('/consumer')) {
    if (role !== 'CONSUMER') {
      return (
        <main className="welcome-shell">
          <section className="panel-card">
            <ErrorState message={`Access restricted: your account role (${role}) cannot open the Consumer Portal.`} />
            <button type="button" className="btn-primary" onClick={() => navigate(rolePortalPath(role))}>
              Go to your authorized portal
            </button>
          </section>
        </main>
      )
    }
    return <ConsumerPortal session={session} onLogout={() => void handleLogout()} />
  }

  if (pathname.startsWith('/admin')) {
    if (role !== 'ADMIN') {
      return (
        <main className="welcome-shell">
          <section className="panel-card">
            <ErrorState message={`Access restricted: your account role (${role}) cannot open the Admin Portal.`} />
            <button type="button" className="btn-primary" onClick={() => navigate(rolePortalPath(role))}>
              Go to your authorized portal
            </button>
          </section>
        </main>
      )
    }
    return <AdminPortal session={session} onLogout={() => void handleLogout()} />
  }

  if (role !== 'MERCHANT') {
    return (
      <main className="welcome-shell">
        <section className="panel-card">
          <ErrorState message={`Access restricted: your account role (${role}) cannot open the Merchant Portal.`} />
          <button type="button" className="btn-primary" onClick={() => navigate(rolePortalPath(role))}>
            Go to your authorized portal
          </button>
        </section>
      </main>
    )
  }

  if (profileMissing) {
    return (
      <main className="welcome-shell">
        <section className="profile-onboard-card">
          <BrandMark />
          <div className="profile-onboard-intro">
            <span className="eyebrow">MERCHANT PROFILE</span>
            <h1>
              Tell us about
              <br />
              <em>your business.</em>
            </h1>
            <p>Your profile is linked to your authenticated account. Fields are used to personalize the demo experience.</p>
          </div>
          <MerchantProfileForm onSave={saveProfile} />
          <DemoDisclaimerBanner
            title={session.isLocal ? 'Local development identity' : 'Hackathon prototype'}
            message="Not an official Paytm product. No real insurance or payment collection is active."
          />
        </section>
      </main>
    )
  }

  const grantedCount = consents.filter(item => item.status === 'granted').length

  return (
    <div className="app-shell">
      <SidebarNavigation mobileOpen={mobileMenuOpen} onCloseMobile={() => setMobileMenuOpen(false)}>
        <div className="sidebar-label">YOUR ACCOUNT</div>
        <NavButton active={view === 'overview'} icon={<Store size={18} />} label="Overview" onClick={() => setView('overview')} />
        <NavButton active={view === 'profile'} icon={<UserRound size={18} />} label="Merchant profile" onClick={() => setView('profile')} />
        <NavButton active={view === 'consent'} icon={<ShieldCheck size={18} />} label="Consent preferences" onClick={() => setView('consent')} />
        <NavButton active={view === 'history'} icon={<Clock3 size={18} />} label="Consent history" onClick={() => setView('history')} />

        <div className="sidebar-label event-nav-label">SIMULATED EVENTS</div>
        <NavButton active={view === 'simulator'} icon={<CreditCard size={18} />} label="Event simulator" onClick={() => setView('simulator')} />
        <NavButton active={view === 'events' || view === 'event-detail'} icon={<Clock3 size={18} />} label="Event history" onClick={() => setView('events')} />
        <NavButton active={view === 'opportunities'} icon={<ShieldCheck size={18} />} label="Detection history" onClick={() => setView('opportunities')} />

        <div className="sidebar-label event-nav-label">INVOICES</div>
        <NavButton active={view === 'invoice-upload'} icon={<FileText size={18} />} label="Upload invoice" onClick={() => setView('invoice-upload')} />
        <NavButton active={view === 'invoice-history' || view === 'invoice-detail'} icon={<Clock3 size={18} />} label="Invoice history" onClick={() => setView('invoice-history')} />

        <div className="sidebar-label event-nav-label">DEMO INSURANCE</div>
        <NavButton active={view === 'intelligence'} icon={<Sparkles size={18} />} label="Protection intelligence" onClick={() => setView('intelligence')} />
        <NavButton active={view === 'insurance'} icon={<ShieldCheck size={18} />} label="Product catalogue & quotes" onClick={() => setView('insurance')} />
        <NavButton active={view === 'assistant'} icon={<Bot size={18} />} label="Merchant AI Assistant" onClick={() => setView('assistant')} />

        <div className="sidebar-bottom">
          <button className="nav-item" type="button" onClick={() => void handleLogout()}>
            <LogOut size={17} /> Sign out
          </button>
          <div className="profile-mini">
            <div className="avatar">{merchant?.owner_name.slice(0, 1) ?? 'M'}</div>
            <div>
              <b>{merchant?.owner_name}</b>
              <span>{merchant?.business_name}</span>
            </div>
          </div>
        </div>
      </SidebarNavigation>

      <main className="main-area">
        <AppHeader
          title={viewTitle(view)}
          mobileMenuOpen={mobileMenuOpen}
          onOpenMenu={() => setMobileMenuOpen(true)}
          isLocal={session.isLocal}
          ownerInitial={merchant?.owner_name.slice(0, 1) ?? 'M'}
          notificationsOpen={notificationsOpen}
          onToggleNotifications={() => setNotificationsOpen(open => !open)}
          notificationContent={
            <div className="ui-notify-popover" role="region" aria-label="Demo notifications">
              <b>Demo workspace alerts</b>
              <p>{grantedCount} of 4 merchant consents currently active.</p>
              <p>All payment events, quotes, and policies in this prototype are DEMO / SIMULATED only.</p>
              <button className="text-button grant-button" type="button" onClick={() => setView('consent')}>
                Review consents →
              </button>
            </div>
          }
          accountMenu={
            <AccountMenu
              initials={(merchant?.owner_name ?? 'M')
                .split(' ')
                .filter(Boolean)
                .slice(0, 2)
                .map(part => part[0]?.toUpperCase() ?? '')
                .join('') || 'M'}
              displayName={merchant?.owner_name ?? 'Merchant Account'}
              businessName={merchant?.business_name}
              role="Merchant"
              onViewProfile={() => setView('profile')}
              onSettings={() => setView('settings')}
              onHelp={() => setView('help')}
              onSignOut={() => void handleLogout()}
            />
          }
        />

        <section className="dashboard-content account-content">
          {error && (
            <ErrorState message={error} actionLabel="Retry" onAction={() => void loadProfile(session)} />
          )}

          {view === 'overview' && (
            <>
              <div className="greeting-row">
                <div>
                  <p className="date-label">MERCHANT ACCOUNT</p>
                  <h1>Welcome, {merchant?.owner_name.split(' ')[0]}</h1>
                  <p className="subtitle">Your account, consents, synthetic events, invoices, and demo quotes are managed here.</p>
                </div>
                <button className="outline-button" type="button" onClick={() => setView('consent')}>
                  Review consents
                </button>
              </div>

              <DemoDisclaimerBanner />

              <AIStatusCard token={session.accessToken} />

              <InsuranceInsightsCard
                token={session.accessToken}
                onViewQuotes={() => setView('insurance')}
              />

              <ActionCard
                eyebrow="YOUR PRIVACY, YOUR CHOICE"
                title="Stay in control of your data."
                description="Each use of your information has a separate permission. Grant only what you want, and revoke it any time."
                actionLabel="Manage consent preferences"
                onAction={() => setView('consent')}
                icon={<ShieldCheck size={52} />}
              />

              <div className="section-heading">
                <div>
                  <h2>Account overview</h2>
                  <p>Identity, privacy status, and quick shortcuts</p>
                </div>
                <span className="updated-label">
                  <span /> SECURE PROFILE
                </span>
              </div>

              <div className="overview-grid">
                <SummaryCard
                  icon={<UserRound size={18} />}
                  label="MERCHANT"
                  value={merchant?.business_name ?? 'Merchant'}
                  hint={`${merchant?.owner_name ?? ''} · ${merchant?.business_type ?? 'retail'}`}
                  actionLabel="View profile"
                  onAction={() => setView('profile')}
                />
                <SummaryCard
                  icon={<ShieldCheck size={18} />}
                  label="CONSENT STATUS"
                  value={`${grantedCount} of 4 permissions granted`}
                  hint="Each purpose is controlled separately."
                  actionLabel="Manage permissions"
                  onAction={() => setView('consent')}
                />
              </div>

              <DemoWalkthrough token={session.accessToken} consents={consents} onNavigate={setView} />

              <div className="privacy-footnote">
                No live payment data is connected. Future event processing remains blocked until the relevant consent is active.
              </div>
            </>
          )}

          {view === 'profile' && (
            <PageHeader eyebrow="YOUR DETAILS & SETTINGS" title="Merchant profile" subtitle="Your profile is scoped to the signed-in identity.">
              <div className="settings-stack">
                <MerchantProfileForm key={merchant?.updated_at} initial={merchant} onSave={saveProfile} />
                <section className="settings-session-card">
                  <div className="settings-session-head">
                    <div>
                      <h3>Account, security & session</h3>
                      <p>Review your active authentication mode and consent controls.</p>
                    </div>
                    <StatusBadge tone={session.isLocal ? 'warning' : 'success'}>
                      {session.isLocal ? 'Local dev identity' : 'Supabase Auth'}
                    </StatusBadge>
                  </div>
                  <dl className="settings-session-grid">
                    <div>
                      <dt>Merchant ID</dt>
                      <dd>{merchant?.id}</dd>
                    </div>
                    <div>
                      <dt>Active consents</dt>
                      <dd>{grantedCount} of 4 granted</dd>
                    </div>
                  </dl>
                  <div className="settings-session-actions">
                    <button className="outline-button" type="button" onClick={() => setView('consent')}>
                      Manage consent preferences
                    </button>
                    <button className="text-button revoke-button" type="button" onClick={() => void handleLogout()}>
                      Sign out
                    </button>
                  </div>
                </section>
              </div>
            </PageHeader>
          )}

          {view === 'consent' && (
            <PageHeader
              eyebrow="PRIVACY SETTINGS"
              title="Consent preferences"
              subtitle="Each permission is separate and optional. Nothing is selected automatically."
            >
              <div className="consent-explainer">
                <ShieldCheck size={18} />
                <p>
                  Grant a permission only after reading its purpose. Revoking it blocks future processing for that purpose. Earlier consent records remain in your history.
                </p>
              </div>
              <ConsentPreferences consents={consents} onGrant={handleGrant} onRevoke={handleRevoke} />
              <button className="text-button grant-button history-link" type="button" onClick={() => setView('history')}>
                View consent history →
              </button>
            </PageHeader>
          )}

          {view === 'history' && (
            <PageHeader eyebrow="AUDIT TRAIL" title="Consent history" subtitle="A record of every grant and revocation for this merchant.">
              <ConsentHistory records={history} />
            </PageHeader>
          )}

          {view === 'simulator' && (
            <PageHeader
              eyebrow="SIMULATED / DEMO DATA"
              title="Payment event simulator"
              subtitle="Create synthetic merchant events and view the deterministic demo evaluation."
            >
              <PaymentEventSimulator
                token={session.accessToken}
                onManageConsent={() => setView('consent')}
                onCreated={event => {
                  setSelectedEvent(event)
                  setSelectedRisk(null)
                }}
              />
            </PageHeader>
          )}

          {view === 'events' && (
            <PageHeader eyebrow="SYNTHETIC EVENT LOG" title="Event history" subtitle="Only synthetic events created for your merchant are shown.">
              <EventHistory
                token={session.accessToken}
                onSelect={event => {
                  setSelectedEvent(event)
                  setSelectedRisk(event.latest_evaluation ?? null)
                  setView('event-detail')
                }}
              />
            </PageHeader>
          )}

          {view === 'opportunities' && (
            <PageHeader
              eyebrow="DETERMINISTIC DEMO RESULTS"
              title="Restocking detection history"
              subtitle="Potential restocking signals are experimental and are not insurance offers."
            >
              <RestockingHistory
                token={session.accessToken}
                onSelect={result => {
                  setSelectedRisk(result)
                  void getEvent(session.accessToken, result.payment_event_id)
                    .then(setSelectedEvent)
                    .catch(reason => setError(reason.message))
                  setView('event-detail')
                }}
              />
            </PageHeader>
          )}

          {view === 'event-detail' && (
            <PageHeader eyebrow="SIMULATED EVENT DETAILS" title="Event and evaluation" subtitle="Review the synthetic event and its saved rule result.">
              <EventDetails
                token={session.accessToken}
                event={selectedEvent}
                risk={selectedRisk}
                onEvaluate={async event => {
                  try {
                    setSelectedRisk(await evaluateEvent(session.accessToken, event.event_id))
                  } catch (reason) {
                    if (reason instanceof ApiError && reason.status === 403) {
                      setError('Consent required. No detection result was created. Manage consent preferences to continue.')
                    } else {
                      setError(reason instanceof Error ? reason.message : 'Could not evaluate event.')
                    }
                  }
                }}
              />
              <button className="text-button grant-button history-link" type="button" onClick={() => setView('events')}>
                ← Event history
              </button>
            </PageHeader>
          )}

          {view === 'invoice-upload' && (
            <PageHeader
              eyebrow="PRIVATE DOCUMENT INTAKE"
              title="Upload a purchase invoice"
              subtitle="Invoice processing requires its own explicit consent."
            >
              <InvoiceUploader
                token={session.accessToken}
                onManageConsent={() => setView('consent')}
                onUploaded={invoice => {
                  setSelectedInvoice(invoice)
                  setView('invoice-detail')
                }}
              />
              <button className="text-button grant-button history-link" type="button" onClick={() => setView('invoice-history')}>
                View invoice history →
              </button>
            </PageHeader>
          )}

          {view === 'invoice-history' && (
            <PageHeader eyebrow="PRIVATE DOCUMENTS" title="Invoice history" subtitle="Invoices and extraction results belong to your signed-in merchant account.">
              <InvoiceHistory
                token={session.accessToken}
                onSelect={invoice => {
                  void getInvoice(session.accessToken, invoice.invoice_id)
                    .then(value => {
                      setSelectedInvoice(value)
                      setView('invoice-detail')
                    })
                    .catch(reason => setError(reason.message))
                }}
              />
            </PageHeader>
          )}

          {view === 'invoice-detail' && selectedInvoice && (
            <PageHeader
              eyebrow="INVOICE EXTRACTION REVIEW"
              title={selectedInvoice.original_filename}
              subtitle="Check every field and save your corrections before confirming the invoice."
            >
              <InvoiceDetail
                token={session.accessToken}
                invoice={selectedInvoice}
                onChange={setSelectedInvoice}
                onManageConsent={() => setView('consent')}
              />
              <button className="text-button grant-button history-link" type="button" onClick={() => setView('invoice-history')}>
                ← Invoice history
              </button>
            </PageHeader>
          )}

          {view === 'intelligence' && (
            <PageHeader
              eyebrow="SURAKSHA INTELLIGENCE ENGINE"
              title="Protection intelligence & What-If simulator"
              subtitle="Explainable risk graph, potential exposures, and deterministic scenario outcomes."
            >
              <IntelligenceHub token={session.accessToken} onOpenQuotes={() => setView('insurance')} />
            </PageHeader>
          )}

          {view === 'insurance' && (
            <PageHeader
              eyebrow="ILLUSTRATIVE DEMO ONLY"
              title="Insurance discovery"
              subtitle="Explore the versioned demo catalogue and create a non-binding indicative quote preview."
            >
              <InsuranceWorkspace token={session.accessToken} onManageConsent={() => setView('consent')} />
            </PageHeader>
          )}

          {view === 'assistant' && (
            <PageHeader
              eyebrow="CONTEXTUAL AI INTELLIGENCE"
              title="Merchant AI Assistant"
              subtitle="Ask questions grounded in your authenticated merchant profile, consented events, invoices, and demo catalogue."
            >
              <MerchantAssistant
                token={session.accessToken}
                history={assistantHistory}
                onHistoryChange={setAssistantHistory}
              />
            </PageHeader>
          )}

          {view === 'settings' && (
            <PageHeader
              eyebrow="ACCOUNT SETTINGS"
              title="Settings"
              subtitle="Account details, session security, and links to consent preferences."
            >
              <AccountSettingsView
                displayName={merchant?.owner_name ?? 'Merchant Account'}
                businessName={merchant?.business_name}
                role="Merchant"
                email={merchant?.email}
                city={merchant?.city}
                isLocal={session.isLocal}
                onViewProfile={() => setView('profile')}
                onManageConsent={() => setView('consent')}
              />
            </PageHeader>
          )}

          {view === 'help' && (
            <PageHeader
              eyebrow="HELP & SUPPORT"
              title="Help & Support"
              subtitle="Guidance for the suraksh(AI) independent hackathon prototype by Team DATA NOVA."
            >
              <HelpSupportView role="Merchant" />
            </PageHeader>
          )}

          <footer className="page-footer">
            <span>© 2026 Data Nova · Paytm Suraksha AI Hackathon Prototype</span>
            <span>{session.isLocal ? 'Local-only development identity' : 'Authenticated with Supabase Auth'}</span>
          </footer>
        </section>

        <MobileNavigation
          items={[
            { id: 'overview', label: 'Overview', icon: <Store size={17} />, active: view === 'overview', onClick: () => setView('overview') },
            { id: 'consent', label: 'Consents', icon: <ShieldCheck size={17} />, active: view === 'consent', onClick: () => setView('consent') },
            {
              id: 'invoice-upload',
              label: 'Invoices',
              icon: <FileText size={17} />,
              active: view === 'invoice-upload' || view === 'invoice-history' || view === 'invoice-detail',
              onClick: () => setView('invoice-upload'),
            },
            { id: 'insurance', label: 'Insurance', icon: <CreditCard size={17} />, active: view === 'insurance', onClick: () => setView('insurance') },
          ]}
        />
      </main>
    </div>
  )
}

function NavButton({ active, icon, label, onClick }: { active: boolean; icon: ReactNode; label: string; onClick: () => void }) {
  return (
    <button className={`nav-item ${active ? 'active' : ''}`} type="button" onClick={onClick}>
      <span className="nav-icon">{icon}</span>
      {label}
    </button>
  )
}

function viewTitle(view: View) {
  return {
    overview: 'Overview',
    profile: 'Merchant profile',
    consent: 'Consent preferences',
    history: 'Consent history',
    simulator: 'Payment event simulator',
    events: 'Event history',
    opportunities: 'Restocking detection history',
    'event-detail': 'Event details',
    'invoice-upload': 'Upload invoice',
    'invoice-history': 'Invoice history',
    'invoice-detail': 'Invoice review',
    intelligence: 'Protection intelligence',
    insurance: 'Insurance discovery',
    assistant: 'Merchant AI Assistant',
    settings: 'Settings',
    help: 'Help & Support',
  }[view]
}
