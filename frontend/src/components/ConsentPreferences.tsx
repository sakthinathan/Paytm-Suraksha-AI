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
    {consents.map(consent => <article className="consent-card" key={consent.consent_type}>
      <div className="consent-card-head"><span className="consent-symbol"><ShieldCheck size={18}/></span><div><h3>{labels[consent.consent_type]}</h3><p>{consent.purpose}</p></div><span className={`consent-status ${consent.status}`}>{consent.status === 'granted' ? 'Granted' : consent.status === 'revoked' ? 'Revoked' : 'Not granted'}</span></div>
      <div className="consent-card-foot">
        <span>{consent.current_record ? <><Clock3 size={14}/> {consent.status === 'revoked' ? 'Revoked' : 'Granted'} {new Date(consent.status === 'revoked' ? consent.current_record.revoked_at ?? consent.current_record.created_at : consent.current_record.granted_at).toLocaleString()}</> : 'No consent recorded'}</span>
        {consent.status === 'granted' && consent.current_record
          ? <button className="text-button revoke-button" disabled={busyType === consent.consent_type} onClick={() => void revoke(consent.current_record!.id, consent.consent_type)}>Revoke consent</button>
          : <button className="text-button grant-button" disabled={busyType === consent.consent_type} onClick={() => void grant(consent.consent_type)}><CheckCircle2 size={15}/> {busyType === consent.consent_type ? 'Saving…' : 'Give consent'}</button>}
      </div>
    </article>)}
  </section>
}
