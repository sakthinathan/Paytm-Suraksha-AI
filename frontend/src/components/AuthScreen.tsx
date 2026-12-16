import { useState, type FormEvent } from 'react'
import { ArrowUpRight, LockKeyhole } from 'lucide-react'
import type { AuthSession } from '../services/auth'
import { BrandMark, DemoDisclaimerBanner } from './ui'

type Props = {
  supabaseAvailable: boolean
  devAuthEnabled: boolean
  onLogin: (email: string, password: string) => Promise<AuthSession>
  onRegister: (email: string, password: string) => Promise<AuthSession>
  onDevLogin: () => Promise<AuthSession>
  onAuthenticated: (session: AuthSession) => void
}

export function AuthScreen({ supabaseAvailable, devAuthEnabled, onLogin, onRegister, onDevLogin, onAuthenticated }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const form = new FormData(event.currentTarget)
    try {
      const action = mode === 'login' ? onLogin : onRegister
      onAuthenticated(await action(String(form.get('email')), String(form.get('password'))))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Authentication failed.')
    } finally {
      setBusy(false)
    }
  }

  async function localLogin() {
    setBusy(true)
    setError('')
    try {
      onAuthenticated(await onDevLogin())
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Local sign in failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="welcome-shell">
      <section className="welcome-card auth-card">
        <BrandMark />
        <div className="welcome-copy">
          <span className="eyebrow">MERCHANT ACCOUNT</span>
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
              }}
            >
              Create account
            </button>
          </div>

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
              <button className="outline-button" type="button" disabled={busy} onClick={localLogin}>
                Continue with local demo identity
              </button>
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
