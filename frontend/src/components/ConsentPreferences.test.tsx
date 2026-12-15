import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ConsentPreferences } from './ConsentPreferences'
import type { CurrentConsent } from '../types/merchant'

const consents: CurrentConsent[] = [
  { consent_type: 'payment_event_processing', purpose: 'Process simulated payment events.', status: 'not_granted', current_record: null },
  { consent_type: 'restocking_detection', purpose: 'Detect restocking opportunities.', status: 'granted', current_record: { id: 'grant-1', merchant_id: 'merchant-1', consent_type: 'restocking_detection', purpose: 'Detect restocking opportunities.', status: 'granted', consent_text_version: 'v1', granted_at: '2026-12-15T10:00:00Z', revoked_at: null, created_at: '2026-12-15T10:00:00Z' } },
  { consent_type: 'invoice_processing', purpose: 'Process invoices you upload.', status: 'revoked', current_record: { id: 'grant-2', merchant_id: 'merchant-1', consent_type: 'invoice_processing', purpose: 'Process invoices you upload.', status: 'revoked', consent_text_version: 'v1', granted_at: '2026-12-15T10:00:00Z', revoked_at: '2026-12-15T11:00:00Z', created_at: '2026-12-15T10:00:00Z' } },
  { consent_type: 'insurance_offer_notifications', purpose: 'Notify you about demo offers.', status: 'not_granted', current_record: null },
]

describe('ConsentPreferences', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('shows separate explicit grant controls without preselecting consent', () => {
    const onGrant = vi.fn().mockResolvedValue(undefined)
    render(<ConsentPreferences consents={consents} onGrant={onGrant} onRevoke={vi.fn()}/> )
    expect(screen.getAllByText('Not granted')).toHaveLength(2)
    expect(screen.getAllByRole('button', { name: /give consent/i })).toHaveLength(3)
    expect(onGrant).not.toHaveBeenCalled()
    fireEvent.click(screen.getAllByRole('button', { name: /give consent/i })[0])
    expect(onGrant).toHaveBeenCalledWith('payment_event_processing')
  })

  it('asks for confirmation before revocation', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const onRevoke = vi.fn().mockResolvedValue(undefined)
    render(<ConsentPreferences consents={consents} onGrant={vi.fn()} onRevoke={onRevoke}/> )
    fireEvent.click(screen.getAllByRole('button', { name: 'Revoke consent' })[0])
    expect(confirm).toHaveBeenCalled()
    await waitFor(() => expect(onRevoke).not.toHaveBeenCalled())
    confirm.mockReturnValue(true)
    fireEvent.click(screen.getAllByRole('button', { name: 'Revoke consent' })[0])
    await waitFor(() => expect(onRevoke).toHaveBeenCalledWith('grant-1'))
  })
})
