import { useEffect, useState } from 'react'
import type { EventType, PaymentCategory, PaymentEvent, RestockingAIAnalysis, RiskEvent } from '../types/merchant'
import { ApiError, analyzeRestockingWithAI, evaluateEvent, getEvents, getRiskEvents, simulateEvent } from '../services/api'

const eventTypes: EventType[] = ['supplier_payment', 'customer_payment', 'refund', 'cash_withdrawal', 'utility_payment', 'other']
const categories: PaymentCategory[] = ['inventory_restock', 'inventory_purchase', 'other']

// datetime-local inputs expect the browser's local wall-clock time, not UTC.
export function toLocalDateTimeInputValue(date: Date) {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function PaymentEventSimulator({ token, onManageConsent, onCreated }: { token: string; onManageConsent: () => void; onCreated: (event: PaymentEvent) => void }) {
  const [eventType, setEventType] = useState<EventType>('supplier_payment')
  const [amount, setAmount] = useState('15000')
  const [category, setCategory] = useState<PaymentCategory>('inventory_restock')
  const [reference, setReference] = useState('DEMO-SUP-001')
  const [time, setTime] = useState(() => toLocalDateTimeInputValue(new Date()))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState<PaymentEvent | null>(null)
  const [result, setResult] = useState<RiskEvent | null>(null)

  async function create() {
    setError(''); setResult(null)
    if (!Number.isFinite(Number(amount)) || Number(amount) <= 0) { setError('Enter an amount greater than ₹0.'); return }
    if (!time || Number.isNaN(new Date(time).getTime())) { setError('Choose a valid demo timestamp.'); return }
    setBusy(true)
    try { const event = await simulateEvent(token, { event_type: eventType, amount: Number(amount), currency: 'INR', category, merchant_reference: reference.trim(), event_time: new Date(time).toISOString() }); setCreated(event); onCreated(event) }
    catch (reason) { if (reason instanceof ApiError && reason.status === 403) { setError('Consent required. Enable both payment event processing and restocking detection to process demo events.') } else setError(reason instanceof Error ? reason.message : 'Could not create the demo event.') }
    finally { setBusy(false) }
  }
  async function evaluate() {
    if (!created) return
    setError(''); setBusy(true)
    try { setResult(await evaluateEvent(token, created.event_id)) }
    catch (reason) { if (reason instanceof ApiError && reason.status === 403) setError('Consent required. No detection result was created. Manage your consent preferences to continue.')
      else setError(reason instanceof Error ? reason.message : 'Could not evaluate the demo event.') }
    finally { setBusy(false) }
  }
  return <div className="event-tool-grid"><section className="event-form-card"><div className="event-demo-label">SIMULATED / DEMO DATA</div><h2>Create a payment event</h2><p>Generate a synthetic event for this merchant. No live payment source is connected.</p>
    <label>Event type<select value={eventType} onChange={e => setEventType(e.target.value as EventType)}>{eventTypes.map(x => <option key={x} value={x}>{label(x)}</option>)}</select></label>
    <label>Amount (INR)<input aria-label="Amount (INR)" type="number" min="0.01" step="0.01" value={amount} onChange={e => setAmount(e.target.value)}/></label>
    <label>Supplier / merchant reference<input value={reference} onChange={e => setReference(e.target.value)} maxLength={120} placeholder="Demo reference"/></label>
    <label>Demo event time<input type="datetime-local" value={time} onChange={e => setTime(e.target.value)}/></label>
    <label>Demo category<select value={category} onChange={e => setCategory(e.target.value as PaymentCategory)}>{categories.map(x => <option key={x} value={x}>{label(x)}</option>)}</select></label>
    {error && <div className="event-alert" role="alert">{error}{error.startsWith('Consent required') && <button className="text-button" onClick={onManageConsent}>Manage consents →</button>}</div>}
    <button className="primary-button" disabled={busy} onClick={() => void create()}>{busy ? 'Processing…' : 'Generate synthetic event'}</button>
    {created && <div className="created-event"><b>SIMULATED · {label(created.event_type)}</b><span>₹{Number(created.amount).toLocaleString('en-IN')} · {created.event_id}</span><button className="outline-button" disabled={busy} onClick={() => void evaluate()}>{busy ? 'Evaluating…' : 'Evaluate for restocking'}</button></div>}
    {result && <EvaluationResult result={result}/>}</section>
    <aside className="event-rules-card"><span className="eyebrow">EXPERIMENTAL DEMO RULES</span><h3>Deterministic evaluation</h3><p>Potential restocking is a demo signal. It is not an insurance policy or offer.</p><ul><li>Supplier payments only</li><li>Minimum amount ₹5,000</li><li>Inventory purchase/restock category</li><li>At most 2 surfaced opportunities per rolling 24 hours</li><li>At least 30 minutes between opportunities</li></ul><small>Thresholds are configurable and are not insurer-approved underwriting or regulatory requirements.</small></aside></div>
}

export function EventHistory({ token, onSelect }: { token: string; onSelect: (event: PaymentEvent) => void }) {
  const [events, setEvents] = useState<PaymentEvent[]>([]); const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  useEffect(() => { let live = true; getEvents(token).then(x => { if (live) setEvents(x) }).catch(e => { if (live) setError(e.message) }).finally(() => { if (live) setLoading(false) }); return () => { live = false } }, [token])
  if (loading) return <p className="muted-state">Loading simulated events…</p>
  if (error) return <p role="alert" className="event-alert">{error}</p>
  return <div className="event-list">{events.length === 0 ? <p className="muted-state">No simulated events yet.</p> : events.map(event => <button className="event-row" key={event.event_id} onClick={() => onSelect(event)}><span><b>{label(event.event_type)}</b><small>SIMULATED · {new Date(event.event_time).toLocaleString()}</small></span><strong>₹{Number(event.amount).toLocaleString('en-IN')}</strong><span className="decision-chip">{event.latest_evaluation ? label(event.latest_evaluation.decision) : 'Not evaluated'}</span></button>)}</div>
}

export function RestockingHistory({ token, onSelect }: { token: string; onSelect: (result: RiskEvent) => void }) {
  const [items, setItems] = useState<RiskEvent[]>([]); const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  useEffect(() => { let live = true; getRiskEvents(token).then(x => { if (live) setItems(x) }).catch(e => { if (live) setError(e.message) }).finally(() => { if (live) setLoading(false) }); return () => { live = false } }, [token])
  if (loading) return <p className="muted-state">Loading evaluation history…</p>
  if (error) return <p role="alert" className="event-alert">{error}</p>
  return <div className="event-list">{items.length === 0 ? <p className="muted-state">No evaluated events yet.</p> : items.map(item => <button className="event-row" key={item.risk_event_id} onClick={() => onSelect(item)}><span><b>{label(item.decision)}</b><small>Rule {item.rule_version} · {new Date(item.evaluated_at).toLocaleString()}</small></span><span>{item.reason_codes.map(label).join(', ')}</span><span className="decision-chip">{item.eligible ? 'Potential demo signal' : 'No opportunity'}</span></button>)}</div>
}

export function EventDetails({ token, event, risk, onEvaluate }: { token?: string; event: PaymentEvent | null; risk: RiskEvent | null; onEvaluate?: (event: PaymentEvent) => void }) {
  const [analysis, setAnalysis] = useState<RestockingAIAnalysis | null>(null)
  const [aiBusy, setAiBusy] = useState(false)
  const [aiError, setAiError] = useState('')

  async function runAIAnalysis() {
    if (!token || !event) return
    setAiBusy(true)
    setAiError('')
    try {
      setAnalysis(await analyzeRestockingWithAI(token, event.event_id))
    } catch (reason) {
      setAiError(reason instanceof Error ? reason.message : 'AI restocking analysis is currently unavailable.')
    } finally {
      setAiBusy(false)
    }
  }

  return (
    <div className="event-detail-card">
      {event && (
        <>
          <div className="event-demo-label">SIMULATED / DEMO DATA</div>
          <h2>{label(event.event_type)}</h2>
          <dl>
            <dt>Event ID</dt><dd>{event.event_id}</dd>
            <dt>Amount</dt><dd>₹{Number(event.amount).toLocaleString('en-IN')} {event.currency}</dd>
            <dt>Reference</dt><dd>{event.merchant_reference || '—'}</dd>
            <dt>Event time</dt><dd>{new Date(event.event_time).toLocaleString()}</dd>
            <dt>Source</dt><dd>{event.source}</dd>
          </dl>
          {!risk && onEvaluate && <button className="outline-button" onClick={() => onEvaluate(event)}>Evaluate event</button>}
        </>
      )}
      {risk && <EvaluationResult result={risk} />}
      {token && event && risk && (
        <div className="ai-insight-section">
          <button className="outline-button" type="button" disabled={aiBusy} onClick={() => void runAIAnalysis()}>
            {aiBusy ? 'Analyzing with AI…' : 'Run AI restocking analysis'}
          </button>
          {aiError && <p className="event-alert" role="alert">{aiError}</p>}
          {analysis && (
            <div className="ai-insight-panel">
              <span className="insurance-demo-pill">{analysis.is_simulated ? 'SIMULATED DEMO AI' : 'AI-GENERATED ANALYSIS'}</span>
              <h4>Pattern & reasoning ({analysis.provider} · {analysis.model})</h4>
              <p><strong>{analysis.pattern_summary}</strong></p>
              <p>{analysis.reasoning}</p>
              {analysis.uncertainty_notes.length > 0 && (
                <><b>Uncertainty notes</b><ul>{analysis.uncertainty_notes.map(item => <li key={item}>{item}</li>)}</ul></>
              )}
              {analysis.missing_context.length > 0 && (
                <><b>Missing context</b><ul>{analysis.missing_context.map(item => <li key={item}>{item}</li>)}</ul></>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function EvaluationResult({ result }: { result: RiskEvent }) { return <div className={`evaluation-result ${result.decision.toLowerCase()}`}><span className="eyebrow">{label(result.decision)}</span><p>{result.eligible ? 'A potential restocking demo signal was detected. This is not an insurance offer.' : 'No restocking opportunity was surfaced for this event.'}</p><b>Reasons</b><ul>{result.reason_codes.map(x => <li key={x}>{label(x)}</li>)}</ul><small>Rule {result.rule_version} · {new Date(result.evaluated_at).toLocaleString()}</small></div> }
function label(value: string) { return value.toLowerCase().split('_').map(part => part.charAt(0).toUpperCase() + part.slice(1)).join(' ') }
