import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { DemoWalkthrough } from './DemoWalkthrough'
import * as api from '../services/api'

const EMPTY_POLICIES = {
  policy_status: 'SIMULATED_POLICY_HISTORY' as const,
  simulation: true as const,
  is_real_policy: false as const,
  coverage_is_active: false as const,
  policies: [],
}

describe('DemoWalkthrough', () => {
  it('renders 8-step demo guidance with DEMO disclaimer and navigates on action click', async () => {
    vi.spyOn(api, 'getEvents').mockResolvedValue([])
    vi.spyOn(api, 'getRiskEvents').mockResolvedValue([])
    vi.spyOn(api, 'getInvoices').mockResolvedValue([])
    vi.spyOn(api, 'getInsuranceQuotes').mockResolvedValue([])
    vi.spyOn(api, 'getSimulatedPolicies').mockResolvedValue(EMPTY_POLICIES)

    const onNavigate = vi.fn()
    render(
      <DemoWalkthrough
        token="demo-token"
        consents={[
          { consent_type: 'payment_event_processing', purpose: 'Payments', status: 'granted', current_record: null },
          { consent_type: 'restocking_detection', purpose: 'Restocking', status: 'not_granted', current_record: null },
          { consent_type: 'invoice_processing', purpose: 'Invoices', status: 'not_granted', current_record: null },
          { consent_type: 'insurance_offer_notifications', purpose: 'Insurance', status: 'not_granted', current_record: null },
        ]}
        onNavigate={onNavigate}
      />,
    )

    expect(screen.getByText('DEMO / SIMULATED / NON-BINDING')).toBeTruthy()
    await waitFor(() => expect(screen.getByText('0 of 8 stages completed for this merchant.')).toBeTruthy())
    expect(
      screen.getByText('1 of 4 explicit consents granted. Processing remains blocked until the relevant consent is active.'),
    ).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Manage consents/i }))
    expect(onNavigate).toHaveBeenCalledWith('consent')
  })

  it('shows error banner when progress fetch fails with unexpected error', async () => {
    vi.spyOn(api, 'getEvents').mockRejectedValue(new Error('Network unavailable'))
    vi.spyOn(api, 'getRiskEvents').mockResolvedValue([])
    vi.spyOn(api, 'getInvoices').mockResolvedValue([])
    vi.spyOn(api, 'getInsuranceQuotes').mockResolvedValue([])
    vi.spyOn(api, 'getSimulatedPolicies').mockResolvedValue(EMPTY_POLICIES)

    render(<DemoWalkthrough token="demo-token" consents={[]} onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Network unavailable'))
  })
})
