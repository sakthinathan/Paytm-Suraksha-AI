import { useEffect, useState } from 'react'
import { AlertCircle, ShieldAlert, ShieldCheck } from 'lucide-react'
import { getInsuranceInsights } from '../services/api'
import type { InsuranceInsights } from '../types/merchant'
import { StatusBadge } from './ui'

export function InsuranceInsightsCard({
  token,
  onViewQuotes,
}: {
  token: string
  onViewQuotes: () => void
}) {
  const [insights, setInsights] = useState<InsuranceInsights | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    getInsuranceInsights(token)
      .then(data => {
        if (alive) setInsights(data)
      })
      .catch(reason => {
        if (alive) setError(reason instanceof Error ? reason.message : 'Unable to load insurance insights.')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [token])

  if (loading) {
    return (
      <section className="invoice-card" aria-label="Insurance insights">
        <p className="muted-state">Loading merchant insurance insights…</p>
      </section>
    )
  }

  if (error) {
    return (
      <section className="invoice-card" aria-label="Insurance insights">
        <div className="ai-status-head">
          <div>
            <StatusBadge tone="warning">DEMO ONLY · NON-BINDING</StatusBadge>
            <h3>Insurance Insights</h3>
          </div>
        </div>
        <p className="muted-state" role="status">
          <AlertCircle size={14} aria-hidden="true" /> {error}
        </p>
      </section>
    )
  }

  if (!insights || !insights.purchase_intelligence) return null

  const pi = insights.purchase_intelligence
  const detectedCategories = Array.isArray(pi.detected_categories) ? pi.detected_categories : []
  const riskCategories = Array.isArray(insights.potential_risk_categories) ? insights.potential_risk_categories : []
  const recommendations = Array.isArray(insights.recommendations) ? insights.recommendations : []
  return (
    <section className="invoice-card" aria-label="Insurance insights">
      <div className="extraction-heading">
        <div>
          <span className="eyebrow">DEMO ONLY · SIMULATED · NON-BINDING · NO ACTIVE INSURANCE COVERAGE</span>
          <h2>Insurance Insights</h2>
          <p className="muted-state">
            Business category: <b>{insights.merchant_business_type}</b> · Historical confirmed purchases:{' '}
            <b>{pi.confirmed_invoice_count}</b> invoice(s) (₹{pi.total_confirmed_purchase_spend})
            {pi.unconfirmed_invoice_count > 0 && ` · ${pi.unconfirmed_invoice_count} unconfirmed invoice(s) excluded`}
          </p>
        </div>
        <StatusBadge tone={pi.confirmed_invoice_count > 0 ? 'success' : 'warning'}>
          {pi.confirmed_invoice_count > 0 ? 'MERCHANT-CONFIRMED DATA' : 'PROFILE ONLY'}
        </StatusBadge>
      </div>

      {detectedCategories.length > 0 && (
        <div className="invoice-source-note">
          <b>Detected purchase categories:</b>{' '}
          {detectedCategories.map(c => c.replace(/_/g, ' ')).join(', ')} ·{' '}
          <b>Potential risks:</b> {riskCategories.join(', ')}
          <br />
          <small>
            Historical confirmed purchases do not prove current stock on hand.
            {pi.latest_confirmed_at ? ` Last confirmed: ${new Date(pi.latest_confirmed_at).toLocaleString()}.` : ''}
          </small>
        </div>
      )}

      {recommendations.length === 0 ? (
        <p className="muted-state">
          Confirm a supplier invoice to unlock grounded protection category recommendations.
        </p>
      ) : (
        <div className="invoice-line-list">
          {recommendations.map(rec => (
            <article className="invoice-line-card" key={rec.category}>
              <div className="invoice-line-heading">
                <b>
                  {rec.catalogue_available ? (
                    <ShieldCheck size={15} aria-hidden="true" />
                  ) : (
                    <ShieldAlert size={15} aria-hidden="true" />
                  )}{' '}
                  {rec.title}
                </b>
                <StatusBadge tone={rec.catalogue_available ? 'info' : 'warning'}>
                  {rec.catalogue_available ? 'In demo catalogue' : 'Illustrative only · not in catalogue'}
                </StatusBadge>
              </div>
              <p>{rec.relevance_reason}</p>
              <p className="muted-state">
                <b>Evidence:</b> {rec.evidence.join(' · ')}
              </p>
              <p className="muted-state">
                <b>Exclusions / notes:</b> {rec.key_exclusions.join('; ')}
              </p>
              <p className="muted-state">
                <b>Missing info before quoting:</b> {rec.missing_information.join('; ')}
              </p>
              {rec.catalogue_available && (
                <button type="button" className="outline-button" onClick={onViewQuotes}>
                  View illustrative quote
                </button>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
