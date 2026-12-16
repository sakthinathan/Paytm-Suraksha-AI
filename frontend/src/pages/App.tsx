import { useCallback, useEffect, useState } from 'react'
import { Bell, Clock3, CreditCard, LogOut, Menu, ShieldCheck, Store, UserRound, X } from 'lucide-react'
import { AuthScreen } from '../components/AuthScreen'
import { ConsentHistory } from '../components/ConsentHistory'
import { ConsentPreferences } from '../components/ConsentPreferences'
import { DemoWalkthrough } from '../components/DemoWalkthrough'
import { MerchantProfileForm } from '../components/MerchantProfileForm'
import { EventDetails, EventHistory, PaymentEventSimulator, RestockingHistory } from '../components/EventTools'
import { InvoiceDetail, InvoiceHistory, InvoiceUploader } from '../components/InvoiceTools'
import { InsuranceWorkspace } from '../components/InsuranceTools'
import { createLocalSession, login, logout, register, restoreSession, supabase, watchSession, type AuthSession } from '../services/auth'
import { ApiError, createProfile, evaluateEvent, getConsentHistory, getCurrentConsents, getEvent, getInvoice, getMyProfile, grantConsent, revokeConsent, updateProfile } from '../services/api'
import type { ConsentRecord, ConsentType, CurrentConsent, Invoice, Merchant, MerchantCreate, MerchantUpdate, PaymentEvent, RiskEvent } from '../types/merchant'

type View = 'overview' | 'profile' | 'consent' | 'history' | 'simulator' | 'events' | 'opportunities' | 'event-detail' | 'invoice-upload' | 'invoice-history' | 'invoice-detail' | 'insurance'

export default function App() {
  const [session, setSession] = useState<AuthSession | null>(null)
  const [merchant, setMerchant] = useState<Merchant | null>(null)
  const [profileMissing, setProfileMissing] = useState(false)
  const [consents, setConsents] = useState<CurrentConsent[]>([])
  const [history, setHistory] = useState<ConsentRecord[]>([])
  const [view, setView] = useState<View>('overview')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedEvent, setSelectedEvent] = useState<PaymentEvent | null>(null)
  const [selectedRisk, setSelectedRisk] = useState<RiskEvent | null>(null)
  const [selectedInvoice, setSelectedInvoice] = useState<Invoice | null>(null)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  useEffect(() => {
    let active = true
    restoreSession().then(value => { if (active) setSession(value) }).catch(reason => setError(reason instanceof Error ? reason.message : 'Could not restore sign in.')).finally(() => { if (active) setLoading(false) })
    return watchSession(value => { if (active) setSession(value) })
  }, [])

  const loadProfile = useCallback(async (current: AuthSession) => {
    setError('')
    try {
      const result = await getMyProfile(current.accessToken)
      setMerchant(result); setProfileMissing(false)
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 404) { setMerchant(null); setProfileMissing(true) }
      else if (reason instanceof ApiError && reason.status === 401) { void logout(current.isLocal); setSession(null); setError('Your sign-in expired. Please sign in again.') }
      else setError(reason instanceof Error ? reason.message : 'Could not load your merchant profile.')
    }
  }, [])

  useEffect(() => {
    setMerchant(null); setConsents([]); setHistory([]); setProfileMissing(false)
    if (session) void loadProfile(session)
  }, [session, loadProfile])

  const refreshConsents = useCallback(async () => {
    if (!session) return
    const values = await getCurrentConsents(session.accessToken)
    setConsents(values)
  }, [session])

  useEffect(() => { if (session && merchant && (view === 'consent' || view === 'overview')) void refreshConsents().catch(reason => setError(reason.message)) }, [session, merchant, view, refreshConsents])
  useEffect(() => { if (session && merchant && view === 'history') void getConsentHistory(session.accessToken).then(setHistory).catch(reason => setError(reason.message)) }, [session, merchant, view])
  useEffect(() => setMobileMenuOpen(false), [view])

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
    setSession(null); setMerchant(null); setView('overview')
  }

  if (loading) return <main className="loading-screen">Loading secure session…</main>
  if (!session) return <AuthScreen supabaseAvailable={Boolean(supabase)} devAuthEnabled={import.meta.env.VITE_DEV_AUTH_ENABLED === 'true'} onLogin={login} onRegister={register} onDevLogin={createLocalSession} onAuthenticated={setSession}/>
  if (profileMissing) return <main className="welcome-shell"><section className="profile-onboard-card"><Brand/><div className="profile-onboard-intro"><span className="eyebrow">MERCHANT PROFILE</span><h1>Tell us about<br/><em>your business.</em></h1><p>Your profile is linked to your authenticated account. Fields are used to personalize the demo experience.</p></div><MerchantProfileForm onSave={saveProfile}/><DemoNote local={session.isLocal}/></section></main>

  return <div className="app-shell"><button className={`mobile-nav-backdrop ${mobileMenuOpen ? 'open' : ''}`} aria-label="Dismiss navigation backdrop" onClick={() => setMobileMenuOpen(false)}/><aside className={`sidebar ${mobileMenuOpen ? 'mobile-open' : ''}`}><div className="sidebar-mobile-head"><Brand/><button className="icon-button mobile-close" aria-label="Close navigation" onClick={() => setMobileMenuOpen(false)}><X size={22}/></button></div><div className="sidebar-label">YOUR ACCOUNT</div>
    <NavButton active={view === 'overview'} icon={<Store size={18}/>} label="Overview" onClick={() => setView('overview')}/>
    <NavButton active={view === 'profile'} icon={<UserRound size={18}/>} label="Merchant profile" onClick={() => setView('profile')}/>
    <NavButton active={view === 'consent'} icon={<ShieldCheck size={18}/>} label="Consent preferences" onClick={() => setView('consent')}/>
    <NavButton active={view === 'history'} icon={<Clock3 size={18}/>} label="Consent history" onClick={() => setView('history')}/>
    <div className="sidebar-label event-nav-label">SIMULATED EVENTS</div>
    <NavButton active={view === 'simulator'} icon={<CreditCard size={18}/>} label="Event simulator" onClick={() => setView('simulator')}/>
    <NavButton active={view === 'events' || view === 'event-detail'} icon={<Clock3 size={18}/>} label="Event history" onClick={() => setView('events')}/>
    <NavButton active={view === 'opportunities'} icon={<ShieldCheck size={18}/>} label="Detection history" onClick={() => setView('opportunities')}/>
    <div className="sidebar-label event-nav-label">INVOICES</div>
    <NavButton active={view === 'invoice-upload'} icon={<CreditCard size={18}/>} label="Upload invoice" onClick={() => setView('invoice-upload')}/>
    <NavButton active={view === 'invoice-history' || view === 'invoice-detail'} icon={<Clock3 size={18}/>} label="Invoice history" onClick={() => setView('invoice-history')}/>
    <div className="sidebar-label event-nav-label">DEMO INSURANCE</div>
    <NavButton active={view === 'insurance'} icon={<ShieldCheck size={18}/>} label="Product catalogue & quotes" onClick={() => setView('insurance')}/>
    <div className="sidebar-bottom"><button className="nav-item" onClick={() => void handleLogout()}><LogOut size={17}/> Sign out</button><div className="profile-mini"><div className="avatar">{merchant?.owner_name.slice(0,1) ?? 'M'}</div><div><b>{merchant?.owner_name}</b><span>{merchant?.business_name}</span></div></div></div>
  </aside>
  <main className="main-area"><header className="topbar"><div className="topbar-title"><button className="icon-button mobile-menu-toggle" aria-label="Open navigation" aria-expanded={mobileMenuOpen} onClick={() => setMobileMenuOpen(true)}><Menu size={21}/></button><span className="crumb">Account</span><span className="crumb-slash">/</span><b>{viewTitle(view)}</b></div><div className="topbar-right">{session.isLocal && <span className="demo-pill"><span/> Local development identity</span>}<button className="icon-button" aria-label="Notifications"><Bell size={18}/></button><div className="avatar small">{merchant?.owner_name.slice(0,1) ?? 'M'}</div></div></header>
    <section className="dashboard-content account-content">{error && <p className="error-message page-error" role="alert">{error}</p>}
      {view === 'overview' && <><div className="greeting-row"><div><p className="date-label">MERCHANT ACCOUNT</p><h1>Welcome, {merchant?.owner_name.split(' ')[0]}</h1><p className="subtitle">Your account and permissions are managed here.</p></div><button className="outline-button" onClick={() => setView('consent')}>Review consents</button></div>
        <div className="account-hero"><div><span className="hero-tag"><ShieldCheck size={14}/> YOUR PRIVACY, YOUR CHOICE</span><h2>Stay in control of<br/><em>your data.</em></h2><p>Each use of your information has a separate permission. Grant only what you want, and revoke it any time.</p><button className="hero-button" onClick={() => setView('consent')}>Manage consent preferences <span>→</span></button></div><div className="account-hero-icon"><ShieldCheck size={58}/></div></div>
        <div className="section-heading"><div><h2>Account overview</h2><p>Identity and privacy status</p></div><span className="updated-label"><span/> SECURE PROFILE</span></div>
        <div className="overview-grid"><article className="overview-card"><span className="overview-icon"><UserRound size={18}/></span><small>MERCHANT</small><b>{merchant?.business_name}</b><p>{merchant?.owner_name} · {merchant?.business_type}</p><button className="text-button grant-button" onClick={() => setView('profile')}>View profile →</button></article><article className="overview-card"><span className="overview-icon"><ShieldCheck size={18}/></span><small>CONSENT STATUS</small><b>{consents.filter(item => item.status === 'granted').length} of 4 permissions granted</b><p>Each purpose is controlled separately.</p><button className="text-button grant-button" onClick={() => setView('consent')}>Manage permissions →</button></article></div>
        <DemoWalkthrough token={session.accessToken} consents={consents} onNavigate={setView}/>
        <div className="privacy-footnote">No live payment data is connected. Future event processing remains blocked until the relevant consent is active.</div></>}
      {view === 'profile' && (
        <PageHeader eyebrow="YOUR DETAILS" title="Merchant profile" subtitle="Your profile is scoped to the signed-in Supabase identity.">
          <MerchantProfileForm key={merchant?.updated_at} initial={merchant} onSave={saveProfile}/>
        </PageHeader>
      )}
      {view === 'consent' && <PageHeader eyebrow="PRIVACY SETTINGS" title="Consent preferences" subtitle="Each permission is separate and optional. Nothing is selected automatically."><div className="consent-explainer"><ShieldCheck size={18}/><p>Grant a permission only after reading its purpose. Revoking it blocks future processing for that purpose. Earlier consent records remain in your history.</p></div><ConsentPreferences consents={consents} onGrant={handleGrant} onRevoke={handleRevoke}/><button className="text-button grant-button history-link" onClick={() => setView('history')}>View consent history →</button></PageHeader>}
      {view === 'history' && <PageHeader eyebrow="AUDIT TRAIL" title="Consent history" subtitle="A record of every grant and revocation for this merchant."><ConsentHistory records={history}/></PageHeader>}
      {view === 'simulator' && <PageHeader eyebrow="SIMULATED / DEMO DATA" title="Payment event simulator" subtitle="Create synthetic merchant events and view the deterministic demo evaluation."><PaymentEventSimulator token={session.accessToken} onManageConsent={() => setView('consent')} onCreated={event => { setSelectedEvent(event); setSelectedRisk(null) }}/></PageHeader>}
      {view === 'events' && <PageHeader eyebrow="SYNTHETIC EVENT LOG" title="Event history" subtitle="Only synthetic events created for your merchant are shown."><EventHistory token={session.accessToken} onSelect={event => { setSelectedEvent(event); setSelectedRisk(event.latest_evaluation ?? null); setView('event-detail') }}/></PageHeader>}
      {view === 'opportunities' && <PageHeader eyebrow="DETERMINISTIC DEMO RESULTS" title="Restocking detection history" subtitle="Potential restocking signals are experimental and are not insurance offers."><RestockingHistory token={session.accessToken} onSelect={result => { setSelectedRisk(result); void getEvent(session.accessToken, result.payment_event_id).then(setSelectedEvent).catch(reason => setError(reason.message)); setView('event-detail') }}/></PageHeader>}
      {view === 'event-detail' && <PageHeader eyebrow="SIMULATED EVENT DETAILS" title="Event and evaluation" subtitle="Review the synthetic event and its saved rule result."><EventDetails event={selectedEvent} risk={selectedRisk} onEvaluate={async event => { try { setSelectedRisk(await evaluateEvent(session.accessToken, event.event_id)) } catch (reason) { if (reason instanceof ApiError && reason.status === 403) setError('Consent required. No detection result was created. Manage consent preferences to continue.') ; else setError(reason instanceof Error ? reason.message : 'Could not evaluate event.') } }}/><button className="text-button grant-button history-link" onClick={() => setView('events')}>← Event history</button></PageHeader>}
      {view === 'invoice-upload' && <PageHeader eyebrow="PRIVATE DOCUMENT INTAKE" title="Upload a purchase invoice" subtitle="Invoice processing requires its own explicit consent."><InvoiceUploader token={session.accessToken} onManageConsent={() => setView('consent')} onUploaded={invoice => { setSelectedInvoice(invoice); setView('invoice-detail') }}/><button className="text-button grant-button history-link" onClick={() => setView('invoice-history')}>View invoice history →</button></PageHeader>}
      {view === 'invoice-history' && <PageHeader eyebrow="PRIVATE DOCUMENTS" title="Invoice history" subtitle="Invoices and extraction results belong to your signed-in merchant account."><InvoiceHistory token={session.accessToken} onSelect={invoice => { void getInvoice(session.accessToken, invoice.invoice_id).then(value => { setSelectedInvoice(value); setView('invoice-detail') }).catch(reason => setError(reason.message)) }}/></PageHeader>}
      {view === 'invoice-detail' && selectedInvoice && <PageHeader eyebrow="INVOICE EXTRACTION REVIEW" title={selectedInvoice.original_filename} subtitle="Check every field and save your corrections before confirming the invoice."><InvoiceDetail token={session.accessToken} invoice={selectedInvoice} onChange={setSelectedInvoice} onManageConsent={() => setView('consent')}/><button className="text-button grant-button history-link" onClick={() => setView('invoice-history')}>← Invoice history</button></PageHeader>}
      {view === 'insurance' && <PageHeader eyebrow="ILLUSTRATIVE DEMO ONLY" title="Insurance discovery" subtitle="Explore the versioned demo catalogue and create a non-binding indicative quote preview."><InsuranceWorkspace token={session.accessToken} onManageConsent={() => setView('consent')}/></PageHeader>}
      <footer className="page-footer"><span>© 2026 Data Nova · Hackathon prototype</span><span>{session.isLocal ? 'Local-only development identity' : 'Authenticated with Supabase Auth'}</span></footer>
    </section>
  </main></div>
}

function Brand() { return <div className="brand"><div className="brand-mark"><ShieldCheck size={20}/></div><div><b>suraksha<span>ai</span></b><small>BY DATA NOVA</small></div></div> }
function DemoNote({ local }: { local: boolean }) { return <div className="demo-note"><span className="demo-dot"/><span><b>{local ? 'Local development identity' : 'Hackathon prototype'}</b><br/>Not an official Paytm product. No real insurance is offered.</span></div> }
function NavButton({ active, icon, label, onClick }: { active: boolean; icon: React.ReactNode; label: string; onClick: () => void }) { return <button className={`nav-item ${active ? 'active' : ''}`} onClick={onClick}><span className="nav-icon">{icon}</span>{label}</button> }
function PageHeader({ eyebrow, title, subtitle, children }: { eyebrow: string; title: string; subtitle: string; children: React.ReactNode }) { return <div className="page-section"><p className="date-label">{eyebrow}</p><h1 className="page-title">{title}</h1><p className="subtitle page-subtitle">{subtitle}</p><div className="page-section-content">{children}</div></div> }
function viewTitle(view: View) { return ({overview:'Overview',profile:'Merchant profile',consent:'Consent preferences',history:'Consent history',simulator:'Payment event simulator',events:'Event history',opportunities:'Restocking detection history','event-detail':'Event details','invoice-upload':'Upload invoice','invoice-history':'Invoice history','invoice-detail':'Invoice review',insurance:'Insurance discovery'})[view] }
