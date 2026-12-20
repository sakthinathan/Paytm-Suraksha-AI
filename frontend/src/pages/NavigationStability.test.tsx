import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AuthSession } from '../services/auth'
import App from './App'

let authListener: ((s: AuthSession | null, event?: string) => void) | null = null

const apiMocks = vi.hoisted(() => ({
  getAuthMe: vi.fn(),
  getMyProfile: vi.fn(),
  getCurrentConsents: vi.fn(),
  getAIStatus: vi.fn(),
}))

vi.mock('../services/auth', () => ({
  restoreSession: vi.fn(async () => ({
    accessToken: 'token-v1',
    userId: 'user-stable-1',
    isLocal: false,
  })),
  watchSession: vi.fn((cb: (s: AuthSession | null) => void) => {
    authListener = cb
    return () => {
      authListener = null
    }
  }),
  supabase: {},
  logout: vi.fn(async () => undefined),
  login: vi.fn(),
  register: vi.fn(),
  createLocalSession: vi.fn(),
}))

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error {
    status = 500
  },
  getAuthMe: apiMocks.getAuthMe,
  assignAuthRole: vi.fn(),
  getMyProfile: apiMocks.getMyProfile,
  getCurrentConsents: apiMocks.getCurrentConsents,
  getConsentHistory: vi.fn(async () => []),
  getEvents: vi.fn(async () => []),
  getRiskEvents: vi.fn(async () => []),
  getInvoices: vi.fn(async () => []),
  getInsuranceInsights: vi.fn(async () => null),
  getInsuranceQuotes: vi.fn(async () => []),
  getSimulatedPolicies: vi.fn(async () => ({
    policy_status: 'SIMULATED_POLICY_HISTORY',
    simulation: true,
    is_real_policy: false,
    coverage_is_active: false,
    policies: [],
  })),
  getAIStatus: apiMocks.getAIStatus,
}))

describe('navigation and session stability', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.history.pushState({}, '', '/merchant')
    apiMocks.getAuthMe.mockResolvedValue({
      user_id: 'user-stable-1',
      email: 'merchant@example.com',
      role: 'MERCHANT',
      has_merchant_profile: true,
      has_consumer_profile: false,
    })
    apiMocks.getMyProfile.mockResolvedValue({
      id: 'm-1',
      owner_name: 'Asha Rao',
      business_name: 'Asha Stores',
      business_type: 'retail',
    })
    apiMocks.getCurrentConsents.mockResolvedValue([])
    apiMocks.getAIStatus.mockResolvedValue({
      mode: 'simulated',
      provider: 'MOCK_PROVIDER',
      model: 'simulated-demo-v1',
      available: true,
      status_label: 'SIMULATED_DEMO',
      reason: 'Simulated demo mode',
      is_simulated: true,
      last_success_at: null,
      last_error_at: null,
      last_error: null,
    })
  })

  it('does not reload or re-fetch profile when token refreshes for the same user', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: /Welcome, Asha/i })
    expect(apiMocks.getAuthMe).toHaveBeenCalledTimes(1)
    expect(apiMocks.getMyProfile).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(apiMocks.getCurrentConsents).toHaveBeenCalledTimes(1))

    // Switch sidebar pages — should not re-fetch consents redundantly
    fireEvent.click(screen.getByRole('button', { name: 'Merchant profile' }))
    await screen.findByRole('heading', { name: /Merchant profile/i })
    expect(apiMocks.getCurrentConsents).toHaveBeenCalledTimes(1)

    // Simulate Supabase TOKEN_REFRESHED / tab focus emitting a new session object for the same user
    act(() => {
      authListener?.(
        {
          accessToken: 'token-v2-refreshed',
          userId: 'user-stable-1',
          isLocal: false,
        },
        'TOKEN_REFRESHED',
      )
    })

    // Simulate repeated SIGNED_IN & transient empty non-SIGNED_OUT emission
    act(() => {
      authListener?.(
        {
          accessToken: 'token-v2-refreshed',
          userId: 'user-stable-1',
          isLocal: false,
        },
        'SIGNED_IN',
      )
      authListener?.(null, 'INITIAL_SESSION')
    })

    // Active view remains mounted and no duplicate auth/profile calls fire
    expect(screen.getByRole('heading', { name: /Merchant profile/i })).toBeTruthy()
    expect(screen.queryByText(/Loading secure session/i)).toBeNull()
    expect(apiMocks.getAuthMe).toHaveBeenCalledTimes(1)
    expect(apiMocks.getMyProfile).toHaveBeenCalledTimes(1)
    expect(window.location.pathname).toBe('/merchant/profile')

    // Explicit SIGNED_OUT cleanly returns to authentication screen
    act(() => {
      authListener?.(null, 'SIGNED_OUT')
    })
    await waitFor(() => expect(screen.getByRole('heading', { name: /Welcome/i })).toBeTruthy())
  })

  it('restores selected merchant route directly on reload', async () => {
    window.history.pushState({}, '', '/merchant/invoice-history')
    render(<App />)
    await screen.findByRole('heading', { name: /Invoice history/i })
    expect(window.location.pathname).toBe('/merchant/invoice-history')
  })
})
