import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, dismissInsuranceQuote, evaluateInsuranceEligibility, explainProtectionWithAI, getInsuranceProducts, getInsuranceQuotes, getInsuranceSignals, getInvoice, getInvoices, previewInsuranceQuote, saveInsuranceQuote } from '../services/api'
import type { EligibilityDecision, InsuranceProduct, Invoice, ProtectionAIExplanation, QuotePreview, RestockingSignal } from '../types/merchant'
import { SimulationWorkspace } from './SimulationWorkspace'

type Props = { token: string; onManageConsent: () => void }

const money = (value: string | number | undefined) => value == null ? '—' : new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(Number(value))
const isSignalRequired = (product: InsuranceProduct) => product.eligibility_configuration.requires_restocking_signal === true

export function InsuranceWorkspace({ token, onManageConsent }: Props) {
  const [products, setProducts] = useState<InsuranceProduct[]>([])
  const [quotes, setQuotes] = useState<QuotePreview[]>([])
  const [selected, setSelected] = useState<InsuranceProduct | null>(null)
  const [activeQuote, setActiveQuote] = useState<QuotePreview | null>(null)
  const [view, setView] = useState<'catalogue' | 'quotes' | 'policies'>('catalogue')
  const [simulationQuoteId, setSimulationQuoteId] = useState<string | null>(null)
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [invoiceDetail, setInvoiceDetail] = useState<Invoice | null>(null)
  const [signals, setSignals] = useState<RestockingSignal[]>([])
  const [invoiceId, setInvoiceId] = useState('')
  const [signalId, setSignalId] = useState('')
  const [sumInsured, setSumInsured] = useState('')
  const [eligibilityDecision, setEligibilityDecision] = useState<EligibilityDecision | null>(null)
  const [inputsOpen, setInputsOpen] = useState(false)
  const [inputsLoading, setInputsLoading] = useState(false)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const previewIdempotencyKey = useRef<string | null>(null)

  useEffect(() => {
    let mounted = true
    getInsuranceProducts(token).then(value => { if (mounted) setProducts(value) }).catch(reason => { if (mounted) setError(message(reason)) }).finally(() => { if (mounted) setLoading(false) })
    return () => { mounted = false }
  }, [token])

  const loadEligibilityInputs = useCallback(async (product: InsuranceProduct) => {
    setInputsLoading(true)
    setError('')
    try {
      const allInvoices = await getInvoices(token)
      const confirmed = allInvoices.filter(item => item.status === 'CONFIRMED')
      setInvoices(confirmed)
      if (isSignalRequired(product)) {
        setSignals(await getInsuranceSignals(token))
      } else {
        setSignals([])
      }
    } catch (reason) {
      setError(message(reason))
    } finally {
      setInputsLoading(false)
    }
  }, [token])

  async function openQuoteForm(product: InsuranceProduct) {
    setSelected(product); setActiveQuote(null); setEligibilityDecision(null); setError(''); setInvoiceDetail(null); setInvoiceId(''); setSignalId('')
    previewIdempotencyKey.current = null
    setSumInsured(product.sum_insured_min)
    setInputsOpen(true)
    await loadEligibilityInputs(product)
  }

  function validateInputs(): string | null {
    if (!selected) return 'Choose a demo product first.'
    if (!invoiceId) return 'Select a confirmed purchase invoice first.'
    const amount = Number(sumInsured)
    const min = Number(selected.sum_insured_min)
    const max = Number(selected.sum_insured_max)
    if (!Number.isFinite(amount) || amount < min || amount > max) {
      return `Requested sum insured must be between ${money(min)} and ${money(max)}.`
    }
    if (isSignalRequired(selected) && !signalId) {
      return 'Select a qualifying restocking signal before continuing.'
    }
    return null
  }

  async function evaluateOnly() {
    if (!selected) return
    const validationErr = validateInputs()
    if (validationErr) { setError(validationErr); return }
    setBusy(true); setError(''); setEligibilityDecision(null)
    try {
      const decision = await evaluateInsuranceEligibility(token, {
        product_id: selected.product_id,
        invoice_id: invoiceId,
        sum_insured: sumInsured || '0',
        risk_event_id: signalId || null,
      })
      setEligibilityDecision(decision)
    } catch (reason) {
      setError(message(reason))
    } finally {
      setBusy(false)
    }
  }

  async function selectInvoice(id: string) {
    setInvoiceId(id); setInvoiceDetail(null); setError(''); previewIdempotencyKey.current = null
    if (!id) return
    try {
      const detail = await getInvoice(token, id)
      setInvoiceDetail(detail)
      const total = Number(detail.confirmed_data?.header.total_amount ?? 0)
      if (total > 0) {
        const suggested = Math.min(total, Number(selected?.sum_insured_max ?? total))
        if (suggested >= Number(selected?.sum_insured_min ?? 0)) setSumInsured(suggested.toFixed(2))
      }
    } catch (reason) { setError(message(reason)) }
  }

  async function createPreview() {
    if (!selected) return
    const validationErr = validateInputs()
    if (validationErr) { setError(validationErr); return }
    setBusy(true); setError('')
    try {
      if (previewIdempotencyKey.current === null) previewIdempotencyKey.current = crypto.randomUUID()
      const quote = await previewInsuranceQuote(token, { product_id: selected.product_id, invoice_id: invoiceId, sum_insured: sumInsured || '0', risk_event_id: signalId || null }, previewIdempotencyKey.current)
      setActiveQuote(quote)
      previewIdempotencyKey.current = null
      if (view === 'quotes') setQuotes(current => [quote, ...current])
    } catch (reason) { setError(message(reason)) } finally { setBusy(false) }
  }

  async function openHistory() {
    setView('quotes'); setSimulationQuoteId(null); setSelected(null); setActiveQuote(null); setError(''); setLoading(true)
    try { setQuotes(await getInsuranceQuotes(token)) } catch (reason) { setError(message(reason)) } finally { setLoading(false) }
  }

  async function updateStatus(action: 'save' | 'dismiss') {
    if (!activeQuote) return
    setBusy(true); setError('')
    try {
      const updated = action === 'save' ? await saveInsuranceQuote(token, activeQuote.quote_id) : await dismissInsuranceQuote(token, activeQuote.quote_id)
      setActiveQuote(updated); setQuotes(current => current.map(item => item.quote_id === updated.quote_id ? updated : item))
    } catch (reason) { setError(message(reason)) } finally { setBusy(false) }
  }

  function message(reason: unknown) {
    if (reason instanceof ApiError && reason.status === 403) return `${reason.message} Manage consent preferences to continue.`
    return reason instanceof Error ? reason.message : 'Could not load the demo insurance catalogue.'
  }

  if (loading && products.length === 0 && view === 'catalogue') return <div className="muted-state" role="status">Loading demo products…</div>

  return <div className="insurance-workspace">
    <div className="insurance-tabs" role="tablist" aria-label="Insurance demo views">
      <button role="tab" aria-selected={view === 'catalogue'} onClick={() => { setView('catalogue'); setError(''); setActiveQuote(null) }}>Product catalogue</button>
      <button role="tab" aria-selected={view === 'quotes'} onClick={() => void openHistory()}>Quote preview history</button>
      <button role="tab" aria-selected={view === 'policies'} onClick={() => { setView('policies'); setSimulationQuoteId(null); setActiveQuote(null); setError('') }}>Simulated policies</button>
    </div>
    {error && <div className="insurance-alert" role="alert">{error}{error.includes('consent') && <button className="text-button" onClick={onManageConsent}>Manage consent preferences →</button>}</div>}
    {view === 'catalogue' && !selected && !activeQuote && <>
      <p className="insurance-boundary">DEMO ONLY · ILLUSTRATIVE PRODUCTS AND PREMIUMS · No insurer approval, binding offer, policy, checkout, or payment.</p>
      {products.length === 0 ? <div className="muted-state">No active demo products are available.</div> : <div className="insurance-product-grid">{products.map(product => <article className="insurance-product-card" key={product.product_id}>
        <span className="insurance-demo-pill">DEMO PRODUCT</span><h2>{product.name}</h2><p>{product.description}</p><div className="insurance-product-facts"><span>Indicative limits</span><b>{money(product.sum_insured_min)} – {money(product.sum_insured_max)}</b><span>Illustrative deductible</span><b>{money(product.deductible)}</b></div><p className="insurance-coverage-short">{product.coverage_description}</p><button className="primary-button" onClick={() => setSelected(product)}>View product details</button>
      </article>)}</div>}
    </>}
    {view === 'catalogue' && selected && !activeQuote && <section className="insurance-detail-card">
      <button className="text-button" onClick={() => { setSelected(null); setInputsOpen(false); setEligibilityDecision(null) }}>← Product catalogue</button><span className="insurance-demo-pill">DEMO PRODUCT · VERSION {selected.version}</span><h2>{selected.name}</h2><p>{selected.description}</p><h3>Illustrative coverage</h3><p>{selected.coverage_description}</p><h3>Covered demo risks</h3><ul>{selected.covered_risks.map(item => <li key={item}>{item}</li>)}</ul><h3>Exclusions</h3><ul>{selected.exclusions.map(item => <li key={item}>{item}</li>)}</ul><div className="insurance-product-facts"><span>Sum insured range</span><b>{money(selected.sum_insured_min)} – {money(selected.sum_insured_max)}</b><span>Illustrative deductible</span><b>{money(selected.deductible)}</b><span>Eligibility rule</span><b>{String(selected.eligibility_configuration.requires_restocking_signal === true ? 'Confirmed invoice and restocking signal required' : 'Confirmed invoice required')}</b></div><p className="insurance-disclaimer">These terms are illustrative demo content only. No insurer has approved them. This screen does not create insurance or guarantee eligibility.</p><button className="primary-button" onClick={() => void openQuoteForm(selected)}>Check eligibility and preview quote</button>
    </section>}
    {view === 'catalogue' && selected && !activeQuote && inputsOpen && <section className="insurance-detail-card insurance-quote-form">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
        <h3>Eligibility inputs</h3>
        <button type="button" className="outline-button" disabled={inputsLoading} onClick={() => void loadEligibilityInputs(selected)}>
          {inputsLoading ? 'Refreshing…' : 'Refresh invoices & signals'}
        </button>
      </div>
      {inputsLoading ? <div className="muted-state" role="status">Loading confirmed invoices and restocking signals…</div> : <>
        {invoices.length === 0 ? (
          <div className="invoice-warning" role="status">
            No confirmed invoices available. Please review and confirm an invoice first.
          </div>
        ) : (
          <label>Confirmed purchase invoice<select aria-label="Confirmed purchase invoice" value={invoiceId} onChange={event => void selectInvoice(event.target.value)}><option value="">Choose a confirmed invoice</option>{invoices.map(invoice => <option key={invoice.invoice_id} value={invoice.invoice_id}>{invoice.original_filename} · {new Date(invoice.confirmed_at ?? invoice.uploaded_at).toLocaleDateString()}</option>)}</select></label>
        )}
        {invoiceDetail?.confirmed_data?.header.total_amount && <p className="insurance-amount-note">Confirmed invoice total: {money(invoiceDetail.confirmed_data.header.total_amount)} {invoiceDetail.confirmed_data.header.currency}</p>}
        <label>Requested sum insured (INR)<input aria-label="Requested sum insured (INR)" type="number" min={selected.sum_insured_min} max={selected.sum_insured_max} step="0.01" value={sumInsured} onChange={event => { setSumInsured(event.target.value); previewIdempotencyKey.current = null }}/></label>
        {isSignalRequired(selected) && (
          signals.length === 0 ? (
            <div className="invoice-warning" role="status">
              No qualifying restocking signal available. Simulate an eligible supplier payment (INR, inventory_restock or inventory_purchase) in Event simulator first.
            </div>
          ) : (
            <label>Qualifying restocking signal<select aria-label="Qualifying restocking signal" value={signalId} onChange={event => { setSignalId(event.target.value); previewIdempotencyKey.current = null }}><option value="">Choose a signal</option>{signals.map(signal => <option key={signal.risk_event_id} value={signal.risk_event_id}>{signal.category.replace(/_/g, ' ')} · {money(signal.amount)} · {new Date(signal.event_time).toLocaleDateString()}</option>)}</select></label>
          )
        )}
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <button type="button" className="outline-button" disabled={busy || !invoiceId} onClick={() => void evaluateOnly()}>{busy ? 'Evaluating…' : 'Evaluate eligibility'}</button>
          <button type="button" className="primary-button" disabled={busy || !invoiceId} onClick={() => void createPreview()}>{busy ? 'Calculating…' : 'Preview illustrative quote'}</button>
        </div>
        {eligibilityDecision && (
          <div className="invoice-source-note" role="status">
            <b>Eligibility result: {eligibilityDecision.status}</b>
            {eligibilityDecision.reasons.length > 0 ? (
              <ul>{eligibilityDecision.reasons.map(r => <li key={r.code}>{r.message}</li>)}</ul>
            ) : (
              <p>All configured demo rules passed for this invoice and restocking signal.</p>
            )}
          </div>
        )}
        <p className="insurance-disclaimer">Eligibility and premium use versioned deterministic demo rules. A preview is not an insurance offer and does not activate cover.</p>
      </>}
    </section>}
    {activeQuote && <QuoteCard token={token} quote={activeQuote} busy={busy} onSave={() => void updateStatus('save')} onDismiss={() => void updateStatus('dismiss')} onBack={() => { setActiveQuote(null); setView('quotes'); void openHistory() }} onContinue={() => { setSimulationQuoteId(activeQuote.quote_id); setView('policies'); setActiveQuote(null) }}/>}
    {view === 'quotes' && !activeQuote && <section className="insurance-detail-card"><h2>Quote preview history</h2>{loading ? <div className="muted-state" role="status">Loading quote previews…</div> : quotes.length === 0 ? <div className="muted-state">No quote previews saved yet.</div> : <div className="insurance-quote-list">{quotes.map(quote => <button className="insurance-quote-row" key={quote.quote_id} onClick={() => setActiveQuote(quote)}><span><b>{String(quote.product.name)}</b><small>{new Date(quote.created_at).toLocaleString()}</small></span><strong>{quote.premium ? money(quote.premium.final_indicative_premium) : 'Eligibility review'}</strong><span className={`insurance-quote-status ${quote.status.toLowerCase()}`}>{quote.status}</span></button>)}</div>}</section>}
    {view === 'policies' && <SimulationWorkspace token={token} initialQuoteId={simulationQuoteId} onManageConsent={onManageConsent}/>}
  </div>
}

function QuoteCard({ token, quote, busy, onSave, onDismiss, onBack, onContinue }: { token: string; quote: QuotePreview; busy: boolean; onSave: () => void; onDismiss: () => void; onBack: () => void; onContinue: () => void }) {
  const eligibility = quote.eligibility as { status?: string; reasons?: { code: string; message: string }[] }
  const product = quote.product as { name?: string; covered_risks?: string[]; exclusions?: string[]; deductible?: string; demo_status?: string }
  const [aiExplanation, setAiExplanation] = useState<ProtectionAIExplanation | null>(null)
  const [aiBusy, setAiBusy] = useState(false)
  const [aiError, setAiError] = useState('')

  async function requestAIExplanation() {
    setAiBusy(true)
    setAiError('')
    try {
      setAiExplanation(await explainProtectionWithAI(token, quote.quote_id))
    } catch (reason) {
      setAiError(reason instanceof Error ? reason.message : 'AI explanation is currently unavailable.')
    } finally {
      setAiBusy(false)
    }
  }

  return <section className="insurance-detail-card insurance-quote-result"><button className="text-button" onClick={onBack}>← Quote history</button><span className="insurance-demo-pill">DEMO PRODUCT</span><h2>{product.name ?? 'Illustrative insurance product'}</h2><p className="insurance-status-line">Eligibility: <b className={`eligibility-${(eligibility.status ?? 'needs_review').toLowerCase()}`}>{eligibility.status ?? 'NEEDS_REVIEW'}</b></p>
    {eligibility.reasons?.length ? <ul className="insurance-reasons">{eligibility.reasons.map(item => <li key={item.code}>{item.message}</li>)}</ul> : <p className="insurance-amount-note">The configured demo rules returned an eligible result for this preview.</p>}
    <h3>Illustrative premium</h3>{quote.premium ? <><strong className="insurance-price">{money(quote.premium.final_indicative_premium)}</strong><p>{quote.premium.explanation}</p><dl className="insurance-breakdown"><dt>Eligible sum insured</dt><dd>{money(quote.premium.eligible_sum_insured)}</dd><dt>Base rate</dt><dd>{quote.premium.base_rate_bps} bps</dd><dt>Category adjustment</dt><dd>{quote.premium.category_adjustment_bps} bps</dd><dt>Base premium before limits</dt><dd>{money(quote.premium.base_premium_before_limits)}</dd>{quote.premium.limit_adjustment && <><dt>Configured premium limit</dt><dd>{quote.premium.limit_adjustment.replace(/_/g, ' ').toLowerCase()}</dd></>}<dt>Base premium</dt><dd>{money(quote.premium.base_premium)}</dd>{quote.premium.tax_breakdown.map(tax => <><dt key={`${tax.name}-name`}>{tax.name} ({tax.rate_bps} bps)</dt><dd key={`${tax.name}-amount`}>{money(tax.amount)}</dd></>)}<dt>Calculation version</dt><dd>{quote.calculation_version}</dd></dl></> : <p>No premium was calculated because the result is not eligible or needs review.</p>}
    <p className="insurance-expiry">Preview expires {new Date(quote.expires_at).toLocaleString()} · {quote.rule_version}</p><p className="insurance-disclaimer">ILLUSTRATIVE PREMIUM · This is not a binding insurance offer. No policy is issued and no payment is collected.</p><div className="insurance-quote-actions"><span className={`insurance-quote-status ${quote.status.toLowerCase()}`}>{quote.status}</span>{quote.status !== 'DISMISSED' && <><button className="outline-button" disabled={busy || quote.status === 'SAVED'} onClick={onSave}>{quote.status === 'SAVED' ? 'Saved' : 'Save preview'}</button><button className="text-button" disabled={busy} onClick={onDismiss}>Dismiss</button>{quote.status === 'SAVED' && eligibility.status === 'ELIGIBLE' && <button className="primary-button" onClick={onContinue}>Review simulation</button>}</>}<button className="outline-button" type="button" disabled={aiBusy} onClick={() => void requestAIExplanation()}>{aiBusy ? 'Generating explanation…' : 'Explain quote with AI'}</button></div>
    {aiError && <div className="insurance-alert" role="alert">{aiError}</div>}
    {aiExplanation && <div className="ai-insight-panel"><span className="insurance-demo-pill">{aiExplanation.is_simulated ? 'SIMULATED DEMO AI' : 'AI-GENERATED EXPLANATION'}</span><h4>AI Protection Summary ({aiExplanation.provider} · {aiExplanation.model})</h4><p>{aiExplanation.relevance_summary}</p>{aiExplanation.ineligibility_reason && <p><b>Why ineligible:</b> {aiExplanation.ineligibility_reason}</p>}<b>Coverage highlights</b><ul>{aiExplanation.coverage_highlights.map(item => <li key={item}>{item}</li>)}</ul><b>Key exclusions</b><ul>{aiExplanation.key_exclusions.map(item => <li key={item}>{item}</li>)}</ul>{aiExplanation.missing_information.length > 0 && <><b>Additional info needed</b><ul>{aiExplanation.missing_information.map(item => <li key={item}>{item}</li>)}</ul></>}<p className="insurance-disclaimer">{aiExplanation.disclaimer}</p></div>}
    <details><summary>Illustrative product coverage and exclusions</summary><h4>Covered demo risks</h4><ul>{product.covered_risks?.map(item => <li key={item}>{item}</li>)}</ul><h4>Exclusions</h4><ul>{product.exclusions?.map(item => <li key={item}>{item}</li>)}</ul><p>Deductible: {money(product.deductible)}</p></details>
  </section>
}
