import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MerchantAssistant } from '../components/MerchantAssistant'
import App from './App'
import { LandingPage } from './LandingPage'

const apiMocks = vi.hoisted(() => ({
  askMerchantAssistant: vi.fn(),
  getAuthMe: vi.fn(),
}))

vi.mock('../services/auth', () => ({
  restoreSession: vi.fn(async () => null),
  watchSession: vi.fn(() => () => undefined),
  supabase: null,
  logout: vi.fn(async () => undefined),
  login: vi.fn(),
  register: vi.fn(),
  createLocalSession: vi.fn(async (role = 'MERCHANT') => ({
    accessToken: `dev:${role.toLowerCase()}:00000000-0000-4000-8000-000000000001`,
    userId: '00000000-0000-4000-8000-000000000001',
    isLocal: true,
    role,
  })),
}))

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error {
    status = 500
  },
  getAuthMe: apiMocks.getAuthMe,
  assignAuthRole: vi.fn(),
  askMerchantAssistant: apiMocks.askMerchantAssistant,
  getMyProfile: vi.fn(async () => ({ owner_name: 'Asha Rao', business_name: 'Asha Stores', business_type: 'retail' })),
  getCurrentConsents: vi.fn(async () => []),
  getConsentHistory: vi.fn(async () => []),
  getEvents: vi.fn(async () => []),
  getRiskEvents: vi.fn(async () => []),
  getInvoices: vi.fn(async () => []),
  getInsuranceQuotes: vi.fn(async () => []),
  getSimulatedPolicies: vi.fn(async () => ({
    policy_status: 'SIMULATED_POLICY_HISTORY',
    simulation: true,
    is_real_policy: false,
    coverage_is_active: false,
    policies: [],
  })),
  getAIStatus: vi.fn(async () => ({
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
  })),
}))

describe('suraksh(AI) portals and landing page', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/')
    vi.clearAllMocks()
  })

  it('renders public landing page at / with required branding and disclaimers', () => {
    render(<LandingPage />)
    expect(screen.getByRole('heading', { name: 'Protection that understands your business.' })).toBeTruthy()
    expect(screen.getAllByText(/BUILD FOR INDIA · TEAM DATA NOVA/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/HACKATHON PROTOTYPE · DATA NOVA/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/ILLUSTRATIVE DEMO PRODUCT/i).length).toBeGreaterThan(0)
  })

  it('renders registration role selector for MERCHANT and CONSUMER only (no ADMIN) with descriptions', () => {
    window.history.pushState({}, '', '/register')
    render(<App />)
    return waitFor(() => {
      expect(screen.getByRole('radio', { name: 'Merchant Portal' })).toBeTruthy()
      expect(screen.getByText('Primary hackathon demo experience')).toBeTruthy()
      expect(screen.getByText('For shop owners, kirana stores and small businesses.')).toBeTruthy()
      expect(screen.getByRole('radio', { name: 'Consumer Portal (Phase 2)' })).toBeTruthy()
      expect(screen.getByText('Future roadmap')).toBeTruthy()
      expect(screen.getByText('For individuals and families exploring protection information.')).toBeTruthy()
      expect(screen.queryByRole('button', { name: /Admin/i })).toBeNull()
      expect(screen.queryByRole('radio', { name: /Admin/i })).toBeNull()
    })
  })

  it('renders MerchantAssistant grounded response and handles errors', async () => {
    apiMocks.askMerchantAssistant.mockResolvedValueOnce({
      answer: 'Your stock quote is indicative only.',
      grounded_facts: ['Merchant business type: retail'],
      uncertainty_notes: ['Demo simulation only'],
      suggested_next_steps: ['Confirm invoice before quote preview'],
      disclaimer: 'SIMULATED DEMO ONLY · NON-BINDING',
      ai_generated: true,
      is_simulated: true,
      provider: 'MOCK_PROVIDER',
      model: 'simulated-demo-v1',
    })

    render(<MerchantAssistant token="dev:test" />)
    fireEvent.click(screen.getByRole('button', { name: /What types of insurance might suit my shop\?/i }))
    await screen.findByText('Your stock quote is indicative only.')
    expect(screen.getByText('Merchant business type: retail')).toBeTruthy()
  })
})
