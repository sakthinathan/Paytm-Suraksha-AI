import { Clock3 } from 'lucide-react'
import type { ConsentRecord } from '../types/merchant'

const labels: Record<string, string> = {
  payment_event_processing: 'Payment event processing',
  restocking_detection: 'Restocking opportunity detection',
  invoice_processing: 'Invoice processing',
  insurance_offer_notifications: 'Insurance offer notifications',
}

export function ConsentHistory({ records }: { records: ConsentRecord[] }) {
  if (!records.length) return <div className="empty-state"><Clock3 size={24}/><b>No consent activity yet</b><span>Your grants and revocations will appear here.</span></div>
  return <ol className="history-list">{records.map(record => <li key={record.id}>
    <span className={`history-mark ${record.status}`}/><div className="history-entry"><div className="history-title"><b>{labels[record.consent_type]}</b><span className={`consent-status ${record.status}`}>{record.status}</span></div><p>{record.status === 'revoked' ? 'Consent revoked' : 'Consent granted'} · {record.purpose}</p><time>{new Date(record.status === 'revoked' ? record.revoked_at ?? record.created_at : record.granted_at).toLocaleString()} · Version: {record.consent_text_version}</time></div>
  </li>)}</ol>
}
