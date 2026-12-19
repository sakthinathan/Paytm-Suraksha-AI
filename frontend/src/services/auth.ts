import { createClient, type Session } from '@supabase/supabase-js'

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY
export const supabase = supabaseUrl && supabaseAnonKey
  ? createClient(supabaseUrl, supabaseAnonKey, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true } })
  : null

export type AuthSession = { accessToken: string; userId: string; isLocal: boolean; role?: 'MERCHANT' | 'CONSUMER' | 'ADMIN' }

function fromSupabaseSession(session: Session | null): AuthSession | null {
  return session ? { accessToken: session.access_token, userId: session.user.id, isLocal: false } : null
}

export async function restoreSession(): Promise<AuthSession | null> {
  if (!supabase) return import.meta.env.VITE_DEV_AUTH_ENABLED === 'true' ? getLocalSession() : null
  const { data, error } = await supabase.auth.getSession()
  if (error) throw error
  return fromSupabaseSession(data.session)
}

export function watchSession(callback: (session: AuthSession | null, event?: string) => void) {
  if (!supabase) return () => undefined
  let lastKey = ''
  const { data } = supabase.auth.onAuthStateChange((event, session) => {
    const mapped = fromSupabaseSession(session)
    const key = `${event}:${mapped?.userId ?? ''}:${mapped?.accessToken ?? ''}`
    if (key === lastKey) return
    lastKey = key
    callback(mapped, event)
  })
  return () => data.subscription.unsubscribe()
}

export async function register(email: string, password: string): Promise<AuthSession> {
  if (!supabase) throw new Error('Supabase Auth is not configured. Use the explicitly enabled local development mode.')
  const { data, error } = await supabase.auth.signUp({ email, password })
  if (error) throw error
  const session = fromSupabaseSession(data.session)
  if (!session) throw new Error('Account created. Verify your email, then sign in to continue.')
  return session
}

export async function login(email: string, password: string): Promise<AuthSession> {
  if (!supabase) throw new Error('Supabase Auth is not configured. Use the explicitly enabled local development mode.')
  const { data, error } = await supabase.auth.signInWithPassword({ email, password })
  if (error) throw error
  if (!data.session) throw new Error('Authentication did not return a session.')
  return fromSupabaseSession(data.session)!
}

export async function createLocalSession(role: 'MERCHANT' | 'CONSUMER' | 'ADMIN' = 'MERCHANT'): Promise<AuthSession> {
  if (import.meta.env.VITE_DEV_AUTH_ENABLED !== 'true') throw new Error('Local development identity is disabled.')
  const userId = crypto.randomUUID()
  const accessToken = role === 'MERCHANT' ? `dev:${userId}` : `dev:${role.toLowerCase()}:${userId}`
  const session: AuthSession = { accessToken, userId, isLocal: true, role }
  localStorage.setItem('suraksha-dev-session', JSON.stringify(session))
  return session
}

export function getLocalSession(): AuthSession | null {
  const value = localStorage.getItem('suraksha-dev-session')
  if (!value) return null
  try { return JSON.parse(value) as AuthSession } catch { localStorage.removeItem('suraksha-dev-session'); return null }
}

export async function logout(isLocal = false): Promise<void> {
  localStorage.removeItem('suraksha-dev-session')
  if (supabase && !isLocal) {
    const { error } = await supabase.auth.signOut()
    if (error) throw error
  }
}
