import { useEffect, useRef, useState } from 'react'
import {
  ApiError,
  cancelSimulatedPolicy,
  createSimulatedPolicy,
  getInsuranceQuote,
  getSimulatedPolicies,
  getSimulatedPolicy,
} from '../services/api'
import type { QuotePreview, SimulatedPolicy, SimulatedPolicyStatus } from '../types/merchant'

type Props = { token: string; initialQuoteId: string | null; onManageConsent: () => void }
const money = (value: unknown) => value == null ? '—' : new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(Number(value))
const disclaimer = 'This is a simulated demonstration only. It is not insurance, a binding offer, proof of coverage, or an insurer decision. No coverage becomes active. No payment or premium is collected.'

export function SimulationWorkspace({ token, initialQuoteId, onManageConsent }: Props) {
  const [quote, setQuote] = useState<QuotePreview | null>(null)
  const [policies, setPolicies] = useState<SimulatedPolicy[]>([])
  const [policy, setPolicy] = useState<SimulatedPolicy | null>(null)
  const [filter, setFilter] = useState<'ALL' | SimulatedPolicyStatus>('ALL')
  const [confirmed, setConfirmed] = useState(false)
  const [cancelReason, setCancelReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const createKey = useRef<string | null>(null)

  useEffect(() => {
    let mounted = true
    if (initialQuoteId) {
      setQuote(null); setPolicy(null); setConfirmed(false); setError(''); setBusy(true)
      getInsuranceQuote(token, initialQuoteId)
        .then(value => { if (mounted) setQuote(value) })
        .catch(reason => { if (mounted) setError(message(reason)) })
        .finally(() => { if (mounted) setBusy(false) })
    } else {
      setQuote(null); setPolicy(null); setError(''); setBusy(true)
      getSimulatedPolicies(token)
        .then(value => { if (mounted) setPolicies(value.policies) })
        .catch(reason => { if (mounted) setError(message(reason)) })
        .finally(() => { if (mounted) setBusy(false) })
    }
    return () => { mounted = false }
  }, [token, initialQuoteId])

  async function loadHistory() {
    setQuote(null); setPolicy(null); setBusy(true); setError('')
    try { setPolicies((await getSimulatedPolicies(token)).policies) } catch (reason) { setError(message(reason)) } finally { setBusy(false) }
  }

  async function simulate() {
    if (!quote || !confirmed) return
    setBusy(true); setError('')
    if (createKey.current === null) createKey.current = crypto.randomUUID()
    try {
      const created = await createSimulatedPolicy(token, quote.quote_id, createKey.current)
      createKey.current = null
      setPolicy(created); setPolicies(current => [created, ...current.filter(item => item.policy_id !== created.policy_id)])
    } catch (reason) { setError(message(reason)) } finally { setBusy(false) }
  }

  async function openPolicy(policyId: string) {
    setBusy(true); setError('')
    try {
      const detail = await getSimulatedPolicy(token, policyId)
      setPolicy(detail); setQuote(null)
      setPolicies(current => current.map(item => item.policy_id === detail.policy_id ? detail : item))
    } catch (reason) { setError(message(reason)) } finally { setBusy(false) }
  }

  async function cancel() {
    if (!policy || !cancelReason.trim()) return
    if (!window.confirm('Cancel this simulated demo record? This does not affect any real insurance or coverage.')) return
    setBusy(true); setError('')
    try {
      const updated = await cancelSimulatedPolicy(token, policy.policy_id, cancelReason.trim())
      setPolicy(updated); setPolicies(current => current.map(item => item.policy_id === updated.policy_id ? updated : item))
      setCancelReason('')
    } catch (reason) { setError(message(reason)) } finally { setBusy(false) }
  }

  function message(reason: unknown) {
    if (reason instanceof ApiError && reason.status === 403) return `${reason.message} Manage consent preferences to continue.`
    return reason instanceof Error ? reason.message : 'Could not load the simulated policy demo.'
  }

  if (busy && !quote && !policy && policies.length === 0) return <div className="muted-state" role="status">Loading simulation…</div>

  const policyStatuses: ('ALL' | SimulatedPolicyStatus)[] = ['ALL', 'SIMULATION_REQUESTED', 'SIMULATED_POLICY_CREATED', 'SIMULATED_POLICY_ACTIVE', 'SIMULATED_POLICY_EXPIRED', 'SIMULATED_POLICY_CANCELLED', 'SIMULATION_FAILED']
  const visiblePolicies = filter === 'ALL' ? policies : policies.filter(item => item.policy_status === filter)
  const product = quote?.product as Record<string, unknown> | undefined
  const eligibility = quote?.eligibility as { status?: string } | undefined
  const expiry = quote ? new Date(quote.expires_at).getTime() <= Date.now() : false

  return <div className="simulation-workspace">
    <p className="simulation-banner"><b>DEMO ONLY · SIMULATED POLICY LIFECYCLE</b><br/>{disclaimer}</p>
    {error && <div className="insurance-alert" role="alert">{error}{error.toLowerCase().includes('consent') && <button className="text-button" onClick={onManageConsent}>Manage consent preferences →</button>}</div>}
    {quote && !policy && <section className="insurance-detail-card simulation-review" aria-labelledby="simulation-review-title">
      <button className="text-button" onClick={() => { setQuote(null); void loadHistory() }}>← Simulated policy history</button>
      <span className="insurance-demo-pill">SIMULATION REVIEW · DEMO ONLY</span>
      <h2 id="simulation-review-title">Review before continuing</h2>
      <div className="simulation-review-grid"><div><h3>{String(product?.name ?? 'Demo product')}</h3><p>Product version {String(product?.version ?? '—')} · Eligibility {eligibility?.status ?? '—'}</p><p>{String(product?.coverage_description ?? 'Illustrative coverage')}</p></div><div><b>Sum insured</b><span>{money(quote.premium?.eligible_sum_insured)}</span><b>Illustrative deductible</b><span>{money(product?.deductible)}</span><b>Indicative premium</b><span>{money(quote.premium?.final_indicative_premium)}</span><b>Quote expires</b><span>{new Date(quote.expires_at).toLocaleString()}</span></div></div>
      <h3>Illustrative covered demo risks</h3><ul>{(product?.covered_risks as string[] | undefined)?.map(item => <li key={item}>{item}</li>)}</ul>
      <h3>Exclusions</h3><ul>{(product?.exclusions as string[] | undefined)?.map(item => <li key={item}>{item}</li>)}</ul>
      {quote.premium && <dl className="insurance-breakdown"><dt>Base rate</dt><dd>{quote.premium.base_rate_bps} bps</dd><dt>Category adjustment</dt><dd>{quote.premium.category_adjustment_bps} bps</dd><dt>Base premium</dt><dd>{money(quote.premium.base_premium)}</dd>{quote.premium.tax_breakdown.map(line => <><dt key={`${line.name}-label`}>{line.name}</dt><dd key={`${line.name}-value`}>{money(line.amount)}</dd></>)}</dl>}
      <p className="simulation-disclaimer">{disclaimer}</p>
      <label className="simulation-confirm-label"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)}/> I understand this continues a simulated demo only and does not create insurance, coverage, a contract, or a payment.</label>
      <button className="primary-button" disabled={!confirmed || busy || quote.status !== 'SAVED' || eligibility?.status !== 'ELIGIBLE' || expiry} onClick={() => void simulate()}>{busy ? 'Creating demo record…' : 'Continue simulation'}</button>
      {(quote.status !== 'SAVED' || eligibility?.status !== 'ELIGIBLE' || expiry) && <p className="insurance-disclaimer">Only a saved, eligible, unexpired quote can continue to simulation.</p>}
    </section>}
    {policy && <PolicyDetail policy={policy} busy={busy} cancelReason={cancelReason} onCancelReason={setCancelReason} onCancel={() => void cancel()} onBack={() => { setPolicy(null); void loadHistory() }}/ >}
    {!quote && !policy && <section className="insurance-detail-card">
      <h2>Simulated policy history</h2>
      <label className="simulation-filter">Filter by simulated status<select value={filter} onChange={event => setFilter(event.target.value as 'ALL' | SimulatedPolicyStatus)}>{policyStatuses.map(item => <option key={item} value={item}>{item === 'ALL' ? 'All statuses' : item.replace(/_/g, ' ')}</option>)}</select></label>
      {busy ? <div className="muted-state" role="status">Refreshing simulated records…</div> : visiblePolicies.length === 0 ? <div className="muted-state">No simulated policy records match this status.</div> : <div className="insurance-quote-list">{visiblePolicies.map(item => <button className="insurance-quote-row" key={item.policy_id} onClick={() => void openPolicy(item.policy_id)}><span><b>{String(item.product_snapshot.name ?? 'Demo product')}</b><small>{item.simulated_reference_number} · {new Date(item.created_at).toLocaleString()}</small></span><span className={`insurance-quote-status ${item.policy_status.toLowerCase()}`}>{item.policy_status}</span><strong>SIMULATED</strong></button>)}</div>}
    </section>}
  </div>
}

function PolicyDetail({ policy, busy, cancelReason, onCancelReason, onCancel, onBack }: { policy: SimulatedPolicy; busy: boolean; cancelReason: string; onCancelReason: (value: string) => void; onCancel: () => void; onBack: () => void }) {
  return <section className="insurance-detail-card simulation-result">
    <button className="text-button" onClick={onBack}>← Simulated policy history</button>
    <span className="insurance-demo-pill">SIMULATED · NOT INSURANCE</span>
    <h2>{String(policy.product_snapshot.name ?? 'Demo product')}</h2>
    <p className="simulation-reference">Simulated reference: <b>{policy.simulated_reference_number}</b></p>
    <div className="simulation-result-status"><span>Simulated status</span><b>{policy.policy_status}</b></div>
    <p><b>Product version:</b> {String(policy.product_snapshot.version ?? '—')}</p>
    <p><b>Simulated start:</b> {policy.simulated_starts_at ? new Date(policy.simulated_starts_at).toLocaleString() : '—'}</p>
    <p><b>Simulated expiry:</b> {policy.simulated_expires_at ? new Date(policy.simulated_expires_at).toLocaleString() : '—'}</p>
    <p className="simulation-disclaimer">{disclaimer} This record is not proof of insurance.</p>
    <details><summary>Quote and product snapshot</summary><p>Coverage: {String(policy.product_snapshot.coverage_description ?? 'Illustrative demo')}</p><p>Deductible: {money(policy.product_snapshot.deductible)}</p><p>Indicative premium: {money((policy.quote_snapshot.premium as Record<string, unknown> | null)?.final_indicative_premium)}</p><h4>Exclusions</h4><ul>{(policy.product_snapshot.exclusions as string[] | undefined)?.map(item => <li key={item}>{item}</li>)}</ul></details>
    <h3>Lifecycle history</h3><ol className="simulation-event-list">{policy.events.map(event => <li key={event.event_id}><b>{event.event_type}</b><span>{new Date(event.created_at).toLocaleString()}</span><small>DEMO ONLY · {Object.entries(event.details).filter(([key]) => key !== 'simulation').map(([key, value]) => `${key.replace(/_/g, ' ')}: ${String(value)}`).join(' · ')}</small></li>)}</ol>
    {policy.policy_status === 'SIMULATED_POLICY_ACTIVE' && <div className="simulation-cancel"><h3>Cancel this demo record</h3><label>Reason for cancellation<textarea aria-label="Reason for cancellation" minLength={3} maxLength={240} value={cancelReason} onChange={event => onCancelReason(event.target.value)} /></label><button className="outline-button" disabled={busy || cancelReason.trim().length < 3} onClick={onCancel}>Cancel simulated record</button><p>Cancellation changes this demonstration record only. No real insurance or coverage exists.</p></div>}
  </section>
}
