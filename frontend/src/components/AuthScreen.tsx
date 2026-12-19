import { useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowUpRight, LockKeyhole } from 'lucide-react'
import type { AuthSession } from '../services/auth'
import type { PortalRole } from '../types/merchant'
import { navigate } from '../utils/router'
import { BrandLockup } from './BrandLockup'
import { DemoDisclaimerBanner } from './ui'

type Props = {
  initialMode?: 'login' | 'register'
  supabaseAvailable: boolean
  devAuthEnabled: boolean
  onLogin: (email: string, password: string) => Promise<AuthSession>
  onRegister: (email: string, password: string, role: Extract<PortalRole, 'MERCHANT' | 'CONSUMER'>) => Promise<AuthSession>
  onDevLogin: (role?: PortalRole) => Promise<AuthSession>
  onAuthenticated: (session: AuthSession) => void
}

export function AuthScreen({ initialMode = 'login', supabaseAvailable, devAuthEnabled, onLogin, onRegister, onDevLogin, onAuthenticated }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>(initialMode)
  const [selectedRole, setSelectedRole] = useState<Extract<PortalRole, 'MERCHANT' | 'CONSUMER'>>('MERCHANT')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const form = new FormData(event.currentTarget)
    try {
      const session =
        mode === 'login'
          ? await onLogin(String(form.get('email')), String(form.get('password')))
          : await onRegister(String(form.get('email')), String(form.get('password')), selectedRole)
      onAuthenticated(session)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Authentication failed.')
    } finally {
      setBusy(false)
    }
  }

  async function localLogin(role: PortalRole = 'MERCHANT') {
    setBusy(true)
    setError('')
    try {
      onAuthenticated(await onDevLogin(role))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Local sign in failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="welcome-shell">
      <section className="welcome-card auth-card">
        <div className="auth-top-bar">
          <BrandLockup tone="light" />
          <button type="button" className="btn-ghost btn-sm" onClick={() => navigate('/')}>
            <ArrowLeft size={14} /> Home
          </button>
        </div>
        <div className="welcome-copy">
          <span className="eyebrow">PORTAL ACCESS</span>
          <h1>
            {mode === 'login' ? (
              <>
                Welcome
                <br />
                <em>back.</em>
              </>
            ) : (
              <>
                Start with
                <br />
                <em>your account.</em>
              </>
            )}
          </h1>
          <p>Sign in securely to manage your merchant profile, consent permissions, and simulated protection workflows.</p>
        </div>

        <div className="auth-form-area">
          <div className="auth-switch">
            <button
              type="button"
              className={mode === 'login' ? 'selected' : ''}
              onClick={() => {
                setMode('login')
                setError('')
                navigate('/login')
              }}
            >
              Sign in
            </button>
            <button
              type="button"
              className={mode === 'register' ? 'selected' : ''}
              onClick={() => {
                setMode('register')
                setError('')
                navigate('/register')
              }}
            >
              Create account
            </button>
          </div>

          {mode === 'register' && (
            <div className="role-selector" role="radiogroup" aria-label="Account role">
              <div className={selectedRole === 'MERCHANT' ? 'role-card active primary' : 'role-card primary'}>
                <button
                  type="button"
                  role="radio"
                  aria-checked={selectedRole === 'MERCHANT'}
                  className={selectedRole === 'MERCHANT' ? 'role-pill active' : 'role-pill'}
                  onClick={() => setSelectedRole('MERCHANT')}
                >
                  Merchant Portal
                </button>
                <div className="role-card-meta">
                  <span className="role-badge role-badge-primary">Primary hackathon demo experience</span>
                  <p className="role-desc">For shop owners, kirana stores and small businesses.</p>
                  <ul className="role-features">
                    <li>Business profile &amp; data consent controls</li>
                    <li>Simulated payment events &amp; restocking detection</li>
                    <li>Invoice upload, AI extraction &amp; review</li>
                    <li>Illustrative quotes &amp; Merchant AI Assistant</li>
                  </ul>
                </div>
              </div>

              <div className={selectedRole === 'CONSUMER' ? 'role-card active roadmap' : 'role-card roadmap'}>
                <button
                  type="button"
                  role="radio"
                  aria-checked={selectedRole === 'CONSUMER'}
                  className={selectedRole === 'CONSUMER' ? 'role-pill active' : 'role-pill'}
                  onClick={() => setSelectedRole('CONSUMER')}
                >
                  Consumer Portal (Phase 2)
                </button>
                <div className="role-card-meta">
                  <span className="role-badge role-badge-roadmap">Future roadmap</span>
                  <p className="role-desc">For individuals and families exploring protection information.</p>
                  <ul className="role-features">
                    <li>Individual profiles &amp; consumer consent</li>
                    <li>Educational protection information</li>
                    <li>Consumer-specific history</li>
                    <li>Consumer AI Assistant</li>
                  </ul>
                </div>
              </div>
            </div>
          )}

          {supabaseAvailable ? (
            <form className="onboard-form" onSubmit={submit}>
              <label>
                Email
                <input name="email" type="email" autoComplete="email" required maxLength={254} placeholder="merchant@example.com" />
              </label>
              <label>
                Password
                <input
                  name="password"
                  type="password"
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  required
                  minLength={8}
                  placeholder="At least 8 characters"
                />
              </label>
              {error && (
                <p className="error-message" role="alert">
                  {error}
                </p>
              )}
              <button className="primary-button" disabled={busy}>
                {busy ? 'Please wait…' : mode === 'login' ? 'Sign in securely' : 'Create account'} <ArrowUpRight size={18} />
              </button>
            </form>
          ) : (
            <p className="auth-unavailable">Supabase Auth credentials are not configured. Sign in with Supabase when credentials are available.</p>
          )}

          {devAuthEnabled && (
            <div className="dev-auth">
              <span>LOCAL DEVELOPMENT ONLY</span>
              <p>This temporary identity mode is explicitly enabled for local work.</p>
              <div className="dev-auth-actions">
                <button className="outline-button" type="button" disabled={busy} onClick={() => localLogin('MERCHANT')}>
                  Continue with local demo identity
                </button>
                <div className="dev-role-row">
                  <button className="btn-secondary btn-sm" type="button" disabled={busy} onClick={() => localLogin('CONSUMER')}>
                    Local Consumer
                  </button>
                  <button className="btn-secondary btn-sm" type="button" disabled={busy} onClick={() => localLogin('ADMIN')}>
                    Local Admin
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>

        {error && !supabaseAvailable && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}

        <div className="auth-security-note">
          <LockKeyhole size={14} aria-hidden="true" />
          <span>Authenticated sessions are scoped strictly to your merchant account.</span>
        </div>

        <DemoDisclaimerBanner
          title="Hackathon prototype"
          message="Paytm Suraksha AI is not an official Paytm product. No real insurance or payment collection is offered."
        />
      </section>
    </main>
  )
}
