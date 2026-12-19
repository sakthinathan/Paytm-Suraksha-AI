import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { BookOpen, Bot, Compass, History, Home, LogOut, ShieldAlert, ShieldCheck, UserRound } from 'lucide-react'
import {
  askConsumerAssistant,
  createConsumerProfile,
  getConsumerCatalogue,
  getConsumerConsents,
  getConsumerHistory,
  getConsumerProfile,
  grantConsumerConsent,
  revokeConsumerConsent,
  updateConsumerProfile,
} from '../services/api'
import type { AuthSession } from '../services/auth'
import type {
  AssistantAnswer,
  ConsumerCatalogueResponse,
  ConsumerConsent,
  ConsumerHistoryResponse,
  ConsumerProfile,
} from '../types/merchant'
import { navigate } from '../utils/router'
import { AccountMenu } from '../components/AccountMenu'
import { AccountSettingsView, HelpSupportView } from '../components/AccountSupportPages'
import {
  ActionCard,
  AppHeader,
  DemoDisclaimerBanner,
  EmptyState,
  ErrorState,
  LoadingState,
  MobileNavigation,
  PageHeader,
  SidebarNavigation,
  StatusBadge,
  SummaryCard,
} from '../components/ui'

type ConsumerView = 'overview' | 'profile' | 'consents' | 'assistant' | 'education' | 'discovery' | 'history' | 'settings' | 'help'

const CONSENT_OPTIONS: Array<{ type: ConsumerConsent['consent_type']; title: string; desc: string }> = [
  {
    type: 'education_personalization',
    title: 'Education Personalization',
    desc: 'Tailor protection literacy and glossary examples to your preferred language and city.',
  },
  {
    type: 'ai_assistant_processing',
    title: 'Consumer AI Assistant Processing',
    desc: 'Allow the Consumer AI Assistant to explain terminology and illustrative concepts.',
  },
  {
    type: 'product_discovery_updates',
    title: 'Illustrative Product Discovery',
    desc: 'View Phase 2 concept previews and non-binding demo explanations.',
  },
]

export function ConsumerPortal({
  session,
  onLogout,
}: {
  session: AuthSession
  onLogout: () => void
}) {
  const [view, setView] = useState<ConsumerView>('overview')
  const [profile, setProfile] = useState<ConsumerProfile | null>(null)
  const [profileMissing, setProfileMissing] = useState(false)
  const [consents, setConsents] = useState<ConsumerConsent[]>([])
  const [catalogue, setCatalogue] = useState<ConsumerCatalogueResponse | null>(null)
  const [history, setHistory] = useState<ConsumerHistoryResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)

  const [question, setQuestion] = useState('')
  const [aiBusy, setAiBusy] = useState(false)
  const [aiError, setAiError] = useState('')
  const [aiAnswers, setAiAnswers] = useState<Array<{ q: string; a: AssistantAnswer }>>([])

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const catPromise = getConsumerCatalogue(session.accessToken)
      const histPromise = getConsumerHistory(session.accessToken)
      try {
        const p = await getConsumerProfile(session.accessToken)
        setProfile(p)
        setProfileMissing(false)
        setConsents(await getConsumerConsents(session.accessToken))
      } catch (reason) {
        if (reason instanceof Error && 'status' in reason && (reason as { status: number }).status === 404) {
          setProfile(null)
          setProfileMissing(true)
        } else {
          throw reason
        }
      }
      setCatalogue(await catPromise)
      setHistory(await histPromise)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load consumer portal.')
    } finally {
      setLoading(false)
    }
  }, [session.accessToken])

  useEffect(() => {
    void loadData()
  }, [loadData])

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const form = new FormData(event.currentTarget)
    const payload = {
      full_name: String(form.get('full_name')),
      city: String(form.get('city')),
      phone: String(form.get('phone') || '') || undefined,
      preferred_language: String(form.get('preferred_language') || 'en'),
    }
    try {
      const saved = profile
        ? await updateConsumerProfile(session.accessToken, payload)
        : await createConsumerProfile(session.accessToken, payload)
      setProfile(saved)
      setProfileMissing(false)
      setConsents(await getConsumerConsents(session.accessToken))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not save consumer profile.')
    } finally {
      setBusy(false)
    }
  }

  async function handleGrant(consentType: ConsumerConsent['consent_type']) {
    setBusy(true)
    setError('')
    try {
      await grantConsumerConsent(session.accessToken, consentType)
      setConsents(await getConsumerConsents(session.accessToken))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not grant consent.')
    } finally {
      setBusy(false)
    }
  }

  async function handleRevoke(consentId: string) {
    setBusy(true)
    setError('')
    try {
      await revokeConsumerConsent(session.accessToken, consentId)
      setConsents(await getConsumerConsents(session.accessToken))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not revoke consent.')
    } finally {
      setBusy(false)
    }
  }

  async function handleAsk(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (question.trim().length < 2) return
    setAiBusy(true)
    setAiError('')
    try {
      const res = await askConsumerAssistant(session.accessToken, question.trim())
      setAiAnswers(prev => [{ q: question.trim(), a: res }, ...prev])
      setQuestion('')
    } catch (reason) {
      setAiError(reason instanceof Error ? reason.message : 'AI assistant unavailable.')
    } finally {
      setAiBusy(false)
    }
  }

  const navItems: Array<{ id: ConsumerView; label: string; icon: ReactNode }> = [
    { id: 'overview', label: 'Consumer Overview', icon: <Home size={18} /> },
    { id: 'profile', label: 'Profile', icon: <UserRound size={18} /> },
    { id: 'consents', label: 'Consent & Privacy', icon: <ShieldCheck size={18} /> },
    { id: 'assistant', label: 'AI Assistant', icon: <Bot size={18} /> },
    { id: 'education', label: 'Protection Education', icon: <BookOpen size={18} /> },
    { id: 'discovery', label: 'Product Discovery', icon: <Compass size={18} /> },
    { id: 'history', label: 'Simulated History', icon: <History size={18} /> },
  ]

  const activeConsentMap = new Map(
    consents.filter(c => c.status === 'granted').map(c => [c.consent_type, c])
  )

  return (
    <div className="app-shell">
      <SidebarNavigation mobileOpen={mobileMenuOpen} onCloseMobile={() => setMobileMenuOpen(false)}>
        <div className="sidebar-label">CONSUMER PORTAL</div>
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
            view === 'settings'
              ? 'Settings'
              : view === 'help'
                ? 'Help & Support'
                : navItems.find(n => n.id === view)?.label ?? 'Consumer Portal'
          }
          mobileMenuOpen={mobileMenuOpen}
          onOpenMenu={() => setMobileMenuOpen(true)}
          isLocal={session.isLocal}
          ownerInitial={profile?.full_name.slice(0, 1) ?? 'C'}
          notificationsOpen={notificationsOpen}
          onToggleNotifications={() => setNotificationsOpen(v => !v)}
          notificationContent={
            <div className="ui-notify-popover" role="region" aria-label="Consumer scope notice">
              <b>Phase 2 Consumer Architecture</b>
              <p>Consumer personal, health, and life products are scoped for Phase 2 and not currently offered.</p>
            </div>
          }
          accountMenu={
            <AccountMenu
              initials={(profile?.full_name ?? 'C')
                .split(' ')
                .filter(Boolean)
                .slice(0, 2)
                .map(part => part[0]?.toUpperCase() ?? '')
                .join('') || 'C'}
              displayName={profile?.full_name ?? 'Consumer Account'}
              role="Consumer"
              onViewProfile={() => setView('profile')}
              onSettings={() => setView('settings')}
              onHelp={() => setView('help')}
              onSignOut={onLogout}
            />
          }
        />

        <section className="dashboard-content account-content">
          <DemoDisclaimerBanner
            title="PHASE 2 CONSUMER PORTAL · NO PERSONAL INSURANCE OFFERED"
            message="The current suraksh(AI) MVP focuses on Merchant Stock and Goods-in-Transit concepts. Personal, health, life, or accident consumer insurance products are not available."
          />

          {error ? <ErrorState message={error} actionLabel="Retry" onAction={() => void loadData()} /> : null}
          {loading ? <LoadingState label="Loading consumer portal…" /> : null}

          {!loading && view === 'overview' ? (
            <div className="dashboard-stack">
              <PageHeader
                eyebrow="CONSUMER PORTAL"
                title={profile ? `Welcome, ${profile.full_name}` : 'Consumer Protection Education'}
                subtitle="Explore insurance literacy, consent governance, and Phase 2 consumer architecture separately from merchant workflows."
              >
                <div className="overview-grid">
                  <SummaryCard
                    icon={<ShieldCheck size={18} />}
                    label="Active Consents"
                    value={activeConsentMap.size}
                    hint="Purpose-specific permissions"
                    actionLabel="Manage consent"
                    onAction={() => setView('consents')}
                  />
                  <SummaryCard
                    icon={<Bot size={18} />}
                    label="Consumer AI"
                    value="Terminology & Privacy"
                    hint="Grounded in approved content"
                    actionLabel="Open Assistant"
                    onAction={() => setView('assistant')}
                  />
                  <SummaryCard
                    icon={<ShieldAlert size={18} />}
                    label="MVP Scope"
                    value="Phase 2 Placeholder"
                    hint="No personal policies offered"
                    actionLabel="Learn more"
                    onAction={() => setView('discovery')}
                  />
                </div>

                <ActionCard
                  eyebrow="PROTECTION LITERACY"
                  title="Understand coverage & quote terminology"
                  description="Learn how sum insured, deductibles, exclusions, and indicative vs binding quotes work."
                  actionLabel="Open Education"
                  onAction={() => setView('education')}
                  icon={<BookOpen size={44} />}
                />
              </PageHeader>
            </div>
          ) : null}

          {!loading && view === 'profile' ? (
            <PageHeader
              eyebrow="CONSUMER PROFILE"
              title={profile ? 'Your Consumer Profile' : 'Create Consumer Profile'}
              subtitle="Stored separately from merchant accounts and merchant inventory."
            >
              <section className="panel-card">
                <form className="onboard-form" onSubmit={saveProfile}>
                  <label>
                    Full Name
                    <input name="full_name" required minLength={2} maxLength={120} defaultValue={profile?.full_name ?? ''} />
                  </label>
                  <label>
                    City
                    <input name="city" required minLength={2} maxLength={80} defaultValue={profile?.city ?? ''} />
                  </label>
                  <label>
                    Phone (optional)
                    <input name="phone" maxLength={20} defaultValue={profile?.phone ?? ''} />
                  </label>
                  <label>
                    Preferred Language
                    <select name="preferred_language" defaultValue={profile?.preferred_language ?? 'en'}>
                      <option value="en">English</option>
                      <option value="hi">Hindi</option>
                      <option value="ta">Tamil</option>
                    </select>
                  </label>
                  <button type="submit" className="btn-primary" disabled={busy}>
                    {busy ? 'Saving…' : profile ? 'Update Profile' : 'Create Consumer Profile'}
                  </button>
                </form>
              </section>
            </PageHeader>
          ) : null}

          {!loading && view === 'consents' ? (
            <PageHeader
              eyebrow="PRIVACY & CONSENT"
              title="Consumer Consent Preferences"
              subtitle="Nothing is preselected. Grant or revoke each permission independently."
            >
              {profileMissing ? (
                <EmptyState
                  title="Create a consumer profile first"
                  description="Consumer consents are tied to your consumer profile."
                  actionLabel="Create Profile"
                  onAction={() => setView('profile')}
                />
              ) : (
                <div className="consent-grid">
                  {CONSENT_OPTIONS.map(opt => {
                    const active = activeConsentMap.get(opt.type)
                    return (
                      <article className="consent-card" key={opt.type}>
                        <div className="consent-head">
                          <strong>{opt.title}</strong>
                          <StatusBadge tone={active ? 'success' : 'neutral'}>
                            {active ? 'Granted' : 'Not granted'}
                          </StatusBadge>
                        </div>
                        <p>{opt.desc}</p>
                        {active ? (
                          <button type="button" className="btn-secondary" disabled={busy} onClick={() => void handleRevoke(active.id)}>
                            Revoke Permission
                          </button>
                        ) : (
                          <button type="button" className="btn-primary" disabled={busy} onClick={() => void handleGrant(opt.type)}>
                            Grant Permission
                          </button>
                        )}
                      </article>
                    )
                  })}
                </div>
              )}
            </PageHeader>
          ) : null}

          {!loading && view === 'assistant' ? (
            <PageHeader
              eyebrow="CONSUMER AI ASSISTANT"
              title="Ask about insurance terminology, privacy, and Phase 2 scope"
              subtitle="Answers strictly use approved catalogue terminology and consumer scope guidelines."
            >
              <section className="panel-card">
                <form className="assistant-form" onSubmit={handleAsk}>
                  <input
                    type="text"
                    value={question}
                    onChange={e => setQuestion(e.target.value)}
                    placeholder="e.g., What is the difference between an indicative quote and a binding policy?"
                    minLength={2}
                    maxLength={1000}
                    required
                  />
                  <button type="submit" className="btn-primary" disabled={aiBusy}>
                    {aiBusy ? 'Thinking…' : 'Ask Assistant'}
                  </button>
                </form>
                {aiBusy ? <LoadingState label="Generating explanation…" /> : null}
                {aiError ? <ErrorState message={aiError} /> : null}
                {aiAnswers.map((item, i) => (
                  <article className="assistant-answer-card" key={`${i}-${item.q}`}>
                    <div className="panel-head">
                      <h4>{item.q}</h4>
                      <StatusBadge tone={item.a.is_simulated ? 'warning' : 'success'}>
                        {item.a.is_simulated ? 'SIMULATED AI' : 'Real AI'}
                      </StatusBadge>
                    </div>
                    <p>{item.a.answer}</p>
                    <p className="muted">{item.a.disclaimer}</p>
                  </article>
                ))}
              </section>
            </PageHeader>
          ) : null}

          {!loading && view === 'education' ? (
            <PageHeader
              eyebrow="PROTECTION EDUCATION"
              title="Key Insurance & Quote Concepts"
              subtitle="Clear, jargon-free explanations to help understand protection terms."
            >
              <div className="overview-grid">
                <article className="overview-card">
                  <strong>Sum Insured</strong>
                  <p>The maximum illustrative limit covered under a concept, grounded in verified asset value.</p>
                </article>
                <article className="overview-card">
                  <strong>Deductible</strong>
                  <p>The portion retained by the policyholder before any hypothetical claim settlement applies.</p>
                </article>
                <article className="overview-card">
                  <strong>Indicative Quote vs Policy</strong>
                  <p>An indicative quote is a non-binding estimate; real policies require licensed insurer underwriting.</p>
                </article>
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'discovery' ? (
            <PageHeader
              eyebrow="PRODUCT DISCOVERY"
              title="Illustrative MVP Concepts"
              subtitle={catalogue?.scope_notice ?? 'Phase 2 consumer protection placeholder.'}
            >
              <div className="overview-grid">
                {catalogue?.illustrative_concepts.map(item => (
                  <article className="overview-card" key={item.id}>
                    <StatusBadge tone="warning">{item.availability}</StatusBadge>
                    <h4>{item.name}</h4>
                    <p>{item.description}</p>
                  </article>
                ))}
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'history' ? (
            <PageHeader
              eyebrow="SIMULATED HISTORY"
              title="Consumer Walkthrough History"
              subtitle={history?.demo_label ?? 'DEMO / SIMULATED / NO REAL COVERAGE'}
            >
              <div className="overview-grid">
                {history?.items.map(item => (
                  <article className="overview-card" key={item.id}>
                    <StatusBadge tone="warning">{item.status}</StatusBadge>
                    <h4>{item.title}</h4>
                    <p>{item.summary}</p>
                  </article>
                ))}
              </div>
            </PageHeader>
          ) : null}

          {!loading && view === 'settings' ? (
            <PageHeader
              eyebrow="ACCOUNT SETTINGS"
              title="Settings"
              subtitle="Consumer account details, session security, and consent preferences."
            >
              <AccountSettingsView
                displayName={profile?.full_name ?? 'Consumer Account'}
                role="Consumer"
                email={profile?.email}
                city={profile?.city}
                isLocal={session.isLocal}
                onViewProfile={() => setView('profile')}
                onManageConsent={() => setView('consents')}
              />
            </PageHeader>
          ) : null}

          {!loading && view === 'help' ? (
            <PageHeader
              eyebrow="HELP & SUPPORT"
              title="Help & Support"
              subtitle="Guidance for the suraksh(AI) Phase 2 Consumer Portal educational experience."
            >
              <HelpSupportView role="Consumer" />
            </PageHeader>
          ) : null}
        </section>

        <MobileNavigation
          items={[
            { id: 'overview', label: 'Overview', icon: <Home size={17} />, active: view === 'overview', onClick: () => setView('overview') },
            { id: 'consents', label: 'Consents', icon: <ShieldCheck size={17} />, active: view === 'consents', onClick: () => setView('consents') },
            { id: 'assistant', label: 'AI Chat', icon: <Bot size={17} />, active: view === 'assistant', onClick: () => setView('assistant') },
            { id: 'discovery', label: 'Discover', icon: <Compass size={17} />, active: view === 'discovery', onClick: () => setView('discovery') },
          ]}
        />
      </main>
    </div>
  )
}
