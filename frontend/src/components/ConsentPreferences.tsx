import { useState } from 'react'
import { CheckCircle2, Clock3, ShieldCheck } from 'lucide-react'
import type { ConsentType, CurrentConsent } from '../types/merchant'

const labels: Record<ConsentType, string> = {
  payment_event_processing: 'Payment event processing',
  restocking_detection: 'Restocking opportunity detection',
  invoice_processing: 'Invoice processing',
  insurance_offer_notifications: 'Insurance offer notifications',
}

type Props = {
  consents: CurrentConsent[]
  onGrant: (type: ConsentType) => Promise<void>
  onRevoke: (consentId: string) => Promise<void>
}

export function ConsentPreferences({ consents, onGrant, onRevoke }: Props) {
  const [busyType, setBusyType] = useState<ConsentType | null>(null)
  const [error, setError] = useState('')

  async function grant(type: ConsentType) {
    setBusyType(type); setError('')
    try { await onGrant(type) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save consent.') }
    finally { setBusyType(null) }
  }

  async function revoke(id: string, type: ConsentType) {
    if (!window.confirm(`Revoke ${labels[type]} consent? Future processing for this purpose will be blocked.`)) return
    setBusyType(type); setError('')
    try { await onRevoke(id) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not revoke consent.') }
    finally { setBusyType(null) }
  }

  return <section className="consent-list" aria-label="Consent preferences">
    {error && <p className="error-message" role="alert">{error}</p>}
    {consents.map(consent => {
      const recordedVersion = consent.current_version ?? consent.current_record?.consent_text_version ?? null
      const isInvoice = consent.consent_type === 'invoice_processing'
      const needsUpgrade = Boolean(
        consent.upgrade_required ??
          (isInvoice && consent.status === 'granted' && recordedVersion && !recordedVersion.toLowerCase().startsWith('v2')),
      )
      const hasMultiProvider = Boolean(
        consent.multi_provider_authorized ??
          (isInvoice && consent.status === 'granted' && recordedVersion && recordedVersion.toLowerCase().startsWith('v2')),
      )
      const scopeLabel = consent.provider_scope?.length
        ? consent.provider_scope.join(', ')
        : hasMultiProvider
          ? 'OpenAI, Google Gemini'
          : isInvoice && consent.status === 'granted'
            ? 'OpenAI only'
            : null
      return <article className="consent-card" key={consent.consent_type}>
        <div className="consent-card-head"><span className="consent-symbol"><ShieldCheck size={18}/></span><div><h3>{labels[consent.consent_type]}</h3><p>{consent.purpose}</p>{recordedVersion && <p className="muted-state">Version: <b>{recordedVersion}</b>{scopeLabel ? ` · Provider scope: ${scopeLabel}` : ''}</p>}</div><span className={`consent-status ${consent.status}`}>{consent.status === 'granted' ? (needsUpgrade ? 'Granted (v1 only)' : 'Granted') : consent.status === 'revoked' ? 'Revoked' : 'Not granted'}</span></div>
        {needsUpgrade && (
          <div className="invoice-warning" role="status">
            <b>Updated AI processing consent required (v2-multi-ai)</b>
            <p>
              Your existing consent ({recordedVersion}) covers primary OpenAI extraction only.
              Google Gemini fallback is <b>not authorized</b> yet.
              {consent.latest_disclosure ? ` ${consent.latest_disclosure}` : ' Granting v2-multi-ai allows OpenAI (primary) and Google Gemini (fallback when OpenAI fails) to extract purchase details for your review.'}
            </p>
            <button
              className="primary-button"
              type="button"
              disabled={busyType === consent.consent_type}
              onClick={() => void grant(consent.consent_type)}
            >
              <CheckCircle2 size={15}/> {busyType === consent.consent_type ? 'Saving…' : 'Grant updated consent (v2-multi-ai)'}
            </button>
          </div>
        )}
        <div className="consent-card-foot">
          <span>{consent.current_record ? <><Clock3 size={14}/> {consent.status === 'revoked' ? 'Revoked' : 'Granted'} {new Date(consent.status === 'revoked' ? consent.current_record.revoked_at ?? consent.current_record.created_at : consent.current_record.granted_at).toLocaleString()} · Text {consent.current_record.consent_text_version}</> : 'No consent recorded'}</span>
          {consent.status === 'granted' && consent.current_record
            ? <button className="text-button revoke-button" disabled={busyType === consent.consent_type} onClick={() => void revoke(consent.current_record!.id, consent.consent_type)}>Revoke consent</button>
            : <button className="text-button grant-button" disabled={busyType === consent.consent_type} onClick={() => void grant(consent.consent_type)}><CheckCircle2 size={15}/> {busyType === consent.consent_type ? 'Saving…' : isInvoice ? 'Give consent (v2-multi-ai)' : 'Give consent'}</button>}
        </div>
      </article>
    })}
  </section>
}
