import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { EventHistory, PaymentEventSimulator, RestockingHistory, toLocalDateTimeInputValue } from './EventTools'
import type { PaymentEvent, RiskEvent } from '../types/merchant'
import { ApiError, evaluateEvent, getEvents, getRiskEvents, simulateEvent } from '../services/api'

vi.mock('../services/api', () => ({ ApiError: class ApiError extends Error { constructor(message: string, readonly status: number) { super(message) } }, evaluateEvent: vi.fn(), getEvents: vi.fn(), getRiskEvents: vi.fn(), simulateEvent: vi.fn() }))
const event: PaymentEvent = { event_id: 'event-1', merchant_id: 'merchant-1', event_type: 'supplier_payment', amount: '15000', currency: 'INR', category: 'inventory_restock', merchant_reference: 'SUP-1', event_time: '2026-01-01T00:00:00Z', source: 'SIMULATOR', description: null, created_at: '2026-01-01T00:00:00Z' }
const result: RiskEvent = { risk_event_id: 'risk-1', merchant_id: 'merchant-1', payment_event_id: 'event-1', decision: 'POTENTIAL_RESTOCKING', eligible: true, reason_codes: ['ELIGIBLE_SUPPLIER_PAYMENT'], suppression_reason: null, rule_version: 'demo-v1', rule_configuration: {}, evaluated_at: '2026-01-01T00:01:00Z', created_at: '2026-01-01T00:01:00Z' }
const mocks = vi.mocked({ simulateEvent, evaluateEvent, getEvents, getRiskEvents })

describe('payment event demo tools', () => {
  beforeEach(() => vi.clearAllMocks())
  it('formats datetime-local defaults in the browser local timezone', () => {
    expect(toLocalDateTimeInputValue(new Date(2026, 11, 19, 9, 7))).toBe('2026-12-19T09:07')
  })
  it('validates a positive amount before submission', async () => {
    render(<PaymentEventSimulator token="t" onManageConsent={vi.fn()} onCreated={vi.fn()}/>); fireEvent.change(screen.getByLabelText('Amount (INR)'), { target: { value: '0' } }); fireEvent.click(screen.getByRole('button', { name: 'Generate synthetic event' })); expect((await screen.findByRole('alert')).textContent).toContain('greater than ₹0'); expect(simulateEvent).not.toHaveBeenCalled()
  })
  it('submits a synthetic event then renders the saved evaluation', async () => {
    mocks.simulateEvent.mockResolvedValue(event); mocks.evaluateEvent.mockResolvedValue(result)
    render(<PaymentEventSimulator token="t" onManageConsent={vi.fn()} onCreated={vi.fn()}/>); fireEvent.click(screen.getByRole('button', { name: 'Generate synthetic event' })); await screen.findByText(/SIMULATED · Supplier Payment/); fireEvent.click(screen.getByRole('button', { name: 'Evaluate for restocking' })); expect(await screen.findByText('Potential Restocking')).toBeTruthy(); expect(screen.getByText(/not an insurance offer/i)).toBeTruthy()
  })
  it('explains consent-required processing and links to consent settings', async () => {
    const failure = new ApiError('blocked', 403); mocks.simulateEvent.mockRejectedValue(failure); const manage = vi.fn()
    render(<PaymentEventSimulator token="t" onManageConsent={manage} onCreated={vi.fn()}/>); fireEvent.click(screen.getByRole('button', { name: 'Generate synthetic event' })); expect((await screen.findByRole('alert')).textContent).toContain('Consent required'); fireEvent.click(screen.getByRole('button', { name: 'Manage consents →' })); expect(manage).toHaveBeenCalled()
  })
  it('shows loaded event history and opportunity history', async () => {
    mocks.getEvents.mockResolvedValue([event]); mocks.getRiskEvents.mockResolvedValue([result]); const { rerender } = render(<EventHistory token="t" onSelect={vi.fn()}/>); expect(await screen.findByText('Supplier Payment')).toBeTruthy(); rerender(<RestockingHistory token="t" onSelect={vi.fn()}/>); expect(await screen.findByText('Potential Restocking')).toBeTruthy()
  })
  it('shows event history loading and error states', async () => {
    mocks.getEvents.mockImplementation(() => new Promise(() => {}))
    const { rerender } = render(<EventHistory token="t" onSelect={vi.fn()}/>); expect(screen.getByText('Loading simulated events…')).toBeTruthy()
    mocks.getEvents.mockRejectedValue(new Error('Network unavailable'))
    rerender(<EventHistory token="other-token" onSelect={vi.fn()}/>); expect((await screen.findByRole('alert')).textContent).toContain('Network unavailable')
  })
})
