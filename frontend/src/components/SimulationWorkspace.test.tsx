import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, cleanup } from '@testing-library/react'
import { SimulationWorkspace } from './SimulationWorkspace'
import { ApiError, cancelSimulatedPolicy, createSimulatedPolicy, getInsuranceQuote, getSimulatedPolicies, getSimulatedPolicy } from '../services/api'
import type { QuotePreview, SimulatedPolicy } from '../types/merchant'

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error { constructor(message: string, readonly status: number) { super(message) } },
  cancelSimulatedPolicy: vi.fn(), createSimulatedPolicy: vi.fn(), getInsuranceQuote: vi.fn(), getSimulatedPolicies: vi.fn(), getSimulatedPolicy: vi.fn(),
}))

const quote: QuotePreview = {
  quote_id: 'quote-1', decision_id: 'decision-1', product: { name: 'Demo Stock Protection', version: '1.0.0', product_version_id: 'version-1', coverage_description: 'Illustrative stock cover', covered_risks: ['Demo fire'], exclusions: ['Theft'], deductible: '500.00' },
  invoice: { invoice_id: 'invoice-1', invoice_version: 1 }, eligibility: { status: 'ELIGIBLE', request: { risk_event_id: null } },
  premium: { currency: 'INR', eligible_sum_insured: '10000.00', base_rate_bps: 100, category_adjustment_bps: 0, effective_rate_bps: 100, base_premium_before_limits: '100.00', minimum_premium: '50.00', maximum_premium: '5000.00', limit_adjustment: null, base_premium: '100.00', tax_breakdown: [], final_indicative_premium: '100.00', calculation_version: 'indicative-v1', explanation: 'Illustrative math.' },
  rule_version: 'rule-v1', calculation_version: 'indicative-v1', status: 'SAVED', expires_at: '2099-01-01T00:00:00Z', dismissed_at: null, created_at: '2026-12-16T00:00:00Z', updated_at: '2026-12-16T00:00:00Z',
}
const policy: SimulatedPolicy = {
  policy_id: 'policy-1', quote_id: 'quote-1', product_snapshot: quote.product, quote_snapshot: { premium: quote.premium, eligibility: quote.eligibility }, simulated_reference_number: 'SIM-1234567890', policy_status: 'SIMULATED_POLICY_ACTIVE', disclaimer_version: 'simulation-disclaimer-v1', simulation: true, is_real_policy: false, coverage_is_active: false,
  confirmed_at: '2026-12-16T00:00:00Z', simulated_starts_at: '2026-12-16T00:00:00Z', simulated_expires_at: '2027-01-15T00:00:00Z', cancellation_reason: null, created_at: '2026-12-16T00:00:00Z', updated_at: '2026-12-16T00:00:00Z',
  events: [{ event_id: 'e1', event_type: 'SIMULATION_REQUESTED', details: { simulation: true }, demo_only: true, created_at: '2026-12-16T00:00:00Z' }, { event_id: 'e2', event_type: 'SIMULATED_POLICY_CREATED', details: {}, demo_only: true, created_at: '2026-12-16T00:00:01Z' }, { event_id: 'e3', event_type: 'SIMULATED_POLICY_ACTIVE', details: {}, demo_only: true, created_at: '2026-12-16T00:00:02Z' }],
}
const mocks = { cancel: vi.mocked(cancelSimulatedPolicy), create: vi.mocked(createSimulatedPolicy), quote: vi.mocked(getInsuranceQuote), policies: vi.mocked(getSimulatedPolicies), policy: vi.mocked(getSimulatedPolicy) }

describe('simulated policy workspace', () => {
  beforeEach(() => { vi.clearAllMocks(); mocks.quote.mockResolvedValue(quote); mocks.policies.mockResolvedValue({ policy_status: 'SIMULATED_POLICY_HISTORY', simulation: true, is_real_policy: false, coverage_is_active: false, policies: [] }) })
  afterEach(() => { cleanup(); vi.restoreAllMocks() })

  it('shows quote review and requires an unchecked explicit confirmation', async () => {
    render(<SimulationWorkspace token="t" initialQuoteId="quote-1" onManageConsent={vi.fn()}/>);
    expect(await screen.findByText('Review before continuing')).toBeTruthy()
    expect(screen.getAllByText(/not insurance, a binding offer/).length).toBeGreaterThan(0)
    const confirmation = screen.getByRole('checkbox') as HTMLInputElement
    expect(confirmation.checked).toBe(false)
    expect((screen.getByRole('button', { name: 'Continue simulation' }) as HTMLButtonElement).disabled).toBe(true)
    expect(mocks.create).not.toHaveBeenCalled()
  })

  it('creates a demo-only policy after confirmation and displays its lifecycle', async () => {
    mocks.create.mockResolvedValue(policy)
    render(<SimulationWorkspace token="t" initialQuoteId="quote-1" onManageConsent={vi.fn()}/>);
    fireEvent.click(await screen.findByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: 'Continue simulation' }))
    expect(await screen.findByText('SIM-1234567890')).toBeTruthy()
    expect(screen.getAllByText('SIMULATED_POLICY_ACTIVE').length).toBeGreaterThan(0)
    expect(screen.getByText(/This record is not proof of insurance/)).toBeTruthy()
    expect(mocks.create).toHaveBeenCalledWith('t', 'quote-1', expect.any(String))
    expect(screen.getAllByText(/DEMO ONLY/).length).toBeGreaterThan(0)
  })

  it('shows simulation request errors without losing the review', async () => {
    mocks.create.mockRejectedValue(new ApiError('Quote preview expired', 409))
    render(<SimulationWorkspace token="t" initialQuoteId="quote-1" onManageConsent={vi.fn()}/>);
    fireEvent.click(await screen.findByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: 'Continue simulation' }))
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByRole('checkbox')).toBeTruthy()
  })

  it('filters policy history, shows details and confirms cancellation with a reason', async () => {
    mocks.policies.mockResolvedValue({ policy_status: 'SIMULATED_POLICY_HISTORY', simulation: true, is_real_policy: false, coverage_is_active: false, policies: [policy] })
    mocks.policy.mockResolvedValue(policy)
    mocks.cancel.mockResolvedValue({ ...policy, policy_status: 'SIMULATED_POLICY_CANCELLED', cancellation_reason: 'Demo complete', events: [...policy.events, { event_id: 'e4', event_type: 'SIMULATED_POLICY_CANCELLED', details: { reason: 'Demo complete' }, demo_only: true, created_at: '2026-12-16T00:00:03Z' }] })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { rerender } = render(<SimulationWorkspace token="t" initialQuoteId={null} onManageConsent={vi.fn()}/>);
    fireEvent.click(await screen.findByRole('button', { name: /SIM-1234567890/ }))
    expect(await screen.findByText(/SIMULATED · NOT INSURANCE/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Reason for cancellation'), { target: { value: 'Demo complete' } })
    fireEvent.click(screen.getByRole('button', { name: 'Cancel simulated record' }))
    await waitFor(() => expect(mocks.cancel).toHaveBeenCalledWith('t', 'policy-1', 'Demo complete'))
    await waitFor(() => expect(screen.getAllByText('SIMULATED_POLICY_CANCELLED').length).toBeGreaterThan(0))
    expect(window.confirm).toHaveBeenCalled()
    rerender(<SimulationWorkspace token="t" initialQuoteId={null} onManageConsent={vi.fn()}/>);
  })
})
