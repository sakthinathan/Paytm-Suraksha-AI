import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'

vi.mock('../services/auth', () => ({
  restoreSession: vi.fn(async () => ({ accessToken: 'test-token', isLocal: true })),
  watchSession: vi.fn(() => () => undefined),
  supabase: null,
  logout: vi.fn(async () => undefined),
  login: vi.fn(), register: vi.fn(), createLocalSession: vi.fn(),
}))

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error { status = 500 },
  getAuthMe: vi.fn(async () => ({ user_id: 'test-user', email: null, role: 'MERCHANT', has_merchant_profile: true, has_consumer_profile: false })),
  getMyProfile: vi.fn(async () => ({ owner_name: 'Asha Rao', business_name: 'Asha Stores', business_type: 'retail' })),
  getCurrentConsents: vi.fn(async () => []),
  getConsentHistory: vi.fn(async () => []),
  getEvents: vi.fn(async () => []),
  getRiskEvents: vi.fn(async () => []),
  getInvoices: vi.fn(async () => []),
  getInsuranceQuotes: vi.fn(async () => []),
  getInsuranceInsights: vi.fn(async () => null),
  getSimulatedPolicies: vi.fn(async () => ({ policy_status: 'SIMULATED_POLICY_HISTORY', simulation: true, is_real_policy: false, coverage_is_active: false, policies: [] })),
  getAIStatus: vi.fn(async () => ({ mode: 'simulated', provider: 'MOCK_PROVIDER', model: 'simulated-demo-v1', available: true, status_label: 'SIMULATED_DEMO', reason: 'Simulated demo mode', is_simulated: true, last_success_at: null, last_error_at: null, last_error: null })),
  analyzeRestockingWithAI: vi.fn(),
  explainProtectionWithAI: vi.fn(),
}))

describe('mobile navigation', () => {
  const originalWidth = window.innerWidth

  afterEach(() => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: originalWidth })
  })

  it('keeps all destinations reachable through an accessible mobile menu', async () => {
    window.history.pushState({}, '', '/merchant')
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 375 })
    render(<App />)
    await screen.findByRole('heading', { name: /welcome/i })
    const open = screen.getByRole('button', { name: 'Open navigation' })
    fireEvent.click(open)
    expect(screen.getByRole('button', { name: 'Close navigation' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Upload invoice' }))
    await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Upload a purchase invoice' })).toHaveLength(2))
    expect(screen.getByRole('button', { name: 'Open navigation' }).getAttribute('aria-expanded')).toBe('false')
  })
})
