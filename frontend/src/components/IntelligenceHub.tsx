import { useEffect, useState, type FormEvent } from 'react'
import { Activity, ArrowRight, Calculator, GitBranch, ShieldAlert, ShieldCheck } from 'lucide-react'
import { getSurakshaIntelligence, runWhatIfScenario } from '../services/api'
import type { RiskGraphNode, SurakshaIntelligence, WhatIfResult } from '../types/merchant'
import { DemoDisclaimerBanner, StatusBadge } from './ui'

const SCENARIOS = [
  { id: 'fire_damage', label: 'What if fire damages my shop?' },
  { id: 'stock_damage', label: 'What if eligible stock is damaged?' },
  { id: 'business_interruption', label: 'What if my shop cannot operate for 10 days?' },
  { id: 'stock_increase', label: 'What if I increase my insured stock value?' },
  { id: 'deductible_change', label: 'What if I choose a different deductible?' },
]

export function IntelligenceHub({
  token,
  onOpenQuotes,
}: {
  token: string
  onOpenQuotes: () => void
}) {
  const [data, setData] = useState<SurakshaIntelligence | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedNode, setSelectedNode] = useState<RiskGraphNode | null>(null)

  const [scenarioType, setScenarioType] = useState('stock_damage')
  const [hypotheticalLoss, setHypotheticalLoss] = useState('200000')
  const [coverageLimit, setCoverageLimit] = useState('300000')
  const [customDeductible, setCustomDeductible] = useState('')
  const [closureDays, setClosureDays] = useState('10')
  const [simBusy, setSimBusy] = useState(false)
  const [simError, setSimError] = useState('')
  const [simResult, setSimResult] = useState<WhatIfResult | null>(null)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    getSurakshaIntelligence(token)
      .then(res => {
        if (!alive) return
        setData(res)
        if (res.risk_graph.nodes.length > 0) setSelectedNode(res.risk_graph.nodes[0])
      })
      .catch(err => {
        if (alive) setError(err instanceof Error ? err.message : 'Unable to load Suraksha Intelligence Engine.')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [token])

  async function handleWhatIf(e: FormEvent) {
    e.preventDefault()
    setSimBusy(true)
    setSimError('')
    try {
      const res = await runWhatIfScenario(token, {
        scenario_type: scenarioType,
        hypothetical_loss: hypotheticalLoss,
        coverage_limit: coverageLimit,
        custom_deductible: customDeductible || undefined,
        closure_days: scenarioType === 'business_interruption' ? Number(closureDays) || 10 : undefined,
      })
      setSimResult(res)
    } catch (err) {
      setSimError(err instanceof Error ? err.message : 'Could not run scenario.')
    } finally {
      setSimBusy(false)
    }
  }

  return (
    <div className="invoice-detail-stack">
      <DemoDisclaimerBanner />

      <section className="invoice-card">
        <div className="extraction-heading">
          <div>
            <span className="eyebrow">SURAKSHA INTELLIGENCE ENGINE · DEMO PROTOTYPE</span>
            <h2>Merchant Protection Intelligence</h2>
            <p className="muted-state">
              Unified view of confirmed invoice purchases, simulated payment signals, explainable risk exposures, and
              What-If scenario math.
            </p>
          </div>
          <button type="button" className="outline-button" onClick={onOpenQuotes}>
            Open Catalogue & Quotes <ArrowRight size={14} />
          </button>
        </div>

        {loading && <p className="muted-state">Analyzing merchant intelligence context…</p>}
        {error && (
          <p className="invoice-alert" role="alert">
            {error}
          </p>
        )}

        {data && (
          <>
            <div className="invoice-header-grid">
              <div className="invoice-line-card">
                <b>Confirmed Purchases</b>
                <p>
                  {data.context.purchase_intelligence.confirmed_invoice_count} invoice(s) · ₹
                  {data.context.purchase_intelligence.total_confirmed_purchase_spend}
                </p>
                <small className="muted-state">Historical purchases (not current stock)</small>
              </div>
              <div className="invoice-line-card">
                <b>Simulated Payment Signals</b>
                <p>
                  {data.context.payment_activity_signals.event_count} event(s) ·{' '}
                  {data.context.restocking_signals.signal_count} restocking signal(s)
                </p>
                <small className="muted-state">{data.context.payment_activity_signals.disclosure}</small>
              </div>
            </div>

            <h3>
              <GitBranch size={16} aria-hidden="true" /> Explainable AI Risk Graph
            </h3>
            <p className="muted-state">
              Select any node below to inspect the exact supporting evidence linking your business activity to catalogue
              products.
            </p>
            <div className="invoice-header-grid" role="list" aria-label="Explainable Risk Graph">
              {data.risk_graph.nodes.map(node => (
                <button
                  key={node.id}
                  type="button"
                  role="listitem"
                  className={`invoice-line-card ${selectedNode?.id === node.id ? 'selected' : ''}`}
                  onClick={() => setSelectedNode(node)}
                  style={{ textAlign: 'left', cursor: 'pointer' }}
                >
                  <StatusBadge tone={node.stage === 'PRODUCT' ? 'success' : node.stage === 'EXPOSURE' ? 'warning' : 'info'}>
                    {node.stage}
                  </StatusBadge>
                  <b style={{ display: 'block', marginTop: 6 }}>{node.title}</b>
                  <small>{node.summary}</small>
                </button>
              ))}
            </div>

            {selectedNode && (
              <div className="invoice-source-note" aria-live="polite">
                <b>Evidence for {selectedNode.title} ({selectedNode.stage}):</b>
                <ul>
                  {selectedNode.evidence.map(ev => (
                    <li key={ev}>{ev}</li>
                  ))}
                </ul>
              </div>
            )}

            <h3>
              <Activity size={16} aria-hidden="true" /> Potential Business Risk Intelligence (Non-Actuarial)
            </h3>
            <div className="invoice-line-list">
              {data.risk_assessments.map(risk => (
                <article className="invoice-line-card" key={risk.risk_category}>
                  <div className="invoice-line-heading">
                    <b>{risk.label}</b>
                    <StatusBadge
                      tone={
                        risk.exposure_status === 'EVIDENCE_AVAILABLE'
                          ? 'success'
                          : risk.exposure_status === 'POTENTIAL_EXPOSURE'
                            ? 'warning'
                            : 'info'
                      }
                    >
                      {risk.exposure_status.replace(/_/g, ' ')}
                    </StatusBadge>
                  </div>
                  <p>{risk.supporting_evidence.join(' ')}</p>
                  <small className="muted-state">
                    Missing info: {risk.missing_information.join('; ')}
                  </small>
                </article>
              ))}
            </div>
          </>
        )}
      </section>

      <section className="invoice-card" aria-label="What-If Insurance Simulator">
        <div className="extraction-heading">
          <div>
            <span className="eyebrow">DETERMINISTIC SCENARIO ENGINE · SIMULATED</span>
            <h3>
              <Calculator size={16} aria-hidden="true" /> What-If Insurance Simulator
            </h3>
            <p className="muted-state">
              Explore hypothetical loss scenarios against actual demo catalogue rules. Never a guaranteed claim payout.
            </p>
          </div>
        </div>

        <form className="invoice-header-grid" onSubmit={e => void handleWhatIf(e)}>
          <label>
            Scenario
            <select value={scenarioType} onChange={e => setScenarioType(e.target.value)}>
              {SCENARIOS.map(s => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Hypothetical loss (INR)
            <input
              type="number"
              min="0"
              step="100"
              value={hypotheticalLoss}
              onChange={e => setHypotheticalLoss(e.target.value)}
              required
            />
          </label>
          <label>
            Coverage limit (INR)
            <input
              type="number"
              min="1000"
              step="1000"
              value={coverageLimit}
              onChange={e => setCoverageLimit(e.target.value)}
              required
            />
          </label>
          <label>
            Optional custom deductible (INR)
            <input
              type="number"
              min="0"
              step="100"
              placeholder="Catalogue default"
              value={customDeductible}
              onChange={e => setCustomDeductible(e.target.value)}
            />
          </label>
          {scenarioType === 'business_interruption' && (
            <label>
              Closure days
              <input
                type="number"
                min="1"
                max="365"
                value={closureDays}
                onChange={e => setClosureDays(e.target.value)}
              />
            </label>
          )}
          <div style={{ display: 'flex', alignItems: 'flex-end' }}>
            <button type="submit" className="primary-button" disabled={simBusy}>
              {simBusy ? 'Calculating…' : 'Simulate scenario'}
            </button>
          </div>
        </form>

        {simError && (
          <p className="invoice-alert" role="alert">
            {simError}
          </p>
        )}

        {simResult && (
          <div className="invoice-line-card" style={{ marginTop: 12 }}>
            <div className="invoice-line-heading">
              <b>
                {simResult.supported ? (
                  <ShieldCheck size={15} aria-hidden="true" />
                ) : (
                  <ShieldAlert size={15} aria-hidden="true" />
                )}{' '}
                {simResult.title}
              </b>
              <StatusBadge tone={simResult.supported ? 'info' : 'warning'}>
                {simResult.supported ? 'ILLUSTRATIVE OUTCOME' : 'NOT SUPPORTED IN CATALOGUE'}
              </StatusBadge>
            </div>
            {simResult.supported ? (
              <>
                <p>
                  Product: <b>{simResult.product_name}</b> · Coverage limit: ₹{simResult.coverage_limit} · Deductible: ₹
                  {simResult.deductible} · <b>Illustrative payable: ₹{simResult.illustrative_payable}</b>
                </p>
                <p className="muted-state">
                  <b>Assumptions:</b> {(simResult.assumptions ?? []).join(' · ')}
                </p>
                <p className="muted-state">
                  <b>Exclusions:</b> {(simResult.applicable_exclusions ?? []).join('; ')}
                </p>
              </>
            ) : (
              <p>{simResult.limitation_reason}</p>
            )}
            <small className="muted-state">{simResult.limitation_reason}</small>
          </div>
        )}
      </section>
    </div>
  )
}
