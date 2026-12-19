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

  it('shows upgrade notice for v1 invoice consent and allows explicit v2-multi-ai grant', async () => {
    const onGrant = vi.fn().mockResolvedValue(undefined)
    const v1Consents: CurrentConsent[] = [
      {
        consent_type: 'invoice_processing',
        purpose: 'Process invoices you upload for review.',
        status: 'granted',
        current_version: 'v1',
        latest_version: 'v2-multi-ai',
        latest_disclosure: 'OpenAI primary, optional Google Gemini fallback.',
        upgrade_required: true,
        multi_provider_authorized: false,
        provider_scope: ['OpenAI'],
        current_record: {
          id: 'grant-v1',
          merchant_id: 'merchant-1',
          consent_type: 'invoice_processing',
          purpose: 'Process invoices you upload for review.',
          status: 'granted',
          consent_text_version: 'v1',
          granted_at: '2026-12-18T10:00:00Z',
          revoked_at: null,
          created_at: '2026-12-18T10:00:00Z',
        },
      },
    ]
    render(<ConsentPreferences consents={v1Consents} onGrant={onGrant} onRevoke={vi.fn()}/>)
    expect(screen.getByText('Granted (v1 only)')).toBeTruthy()
    expect(screen.getByText(/Updated AI processing consent required \(v2-multi-ai\)/)).toBeTruthy()
    expect(screen.getByText(/not authorized/i)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Grant updated consent \(v2-multi-ai\)/i }))
    await waitFor(() => expect(onGrant).toHaveBeenCalledWith('invoice_processing'))
  })
})
