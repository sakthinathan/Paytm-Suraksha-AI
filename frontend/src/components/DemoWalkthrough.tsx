import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Circle, RefreshCw } from 'lucide-react'
import { ApiError, getEvents, getInsuranceQuotes, getInvoices, getRiskEvents, getSimulatedPolicies } from '../services/api'
import type { CurrentConsent } from '../types/merchant'

export type DemoStepView = 'consent' | 'simulator' | 'opportunities' | 'invoice-upload' | 'insurance'

interface DemoWalkthroughProps {
  token: string
  consents: CurrentConsent[]
  onNavigate: (view: DemoStepView) => void
}

interface JourneyCounts {
  events: number
  opportunities: number
  confirmedInvoices: number
  totalInvoices: number
  savedQuotes: number
  totalQuotes: number
  policies: number
}

const EMPTY_COUNTS: JourneyCounts = {
  events: 0,
  opportunities: 0,
  confirmedInvoices: 0,
  totalInvoices: 0,
  savedQuotes: 0,
  totalQuotes: 0,
  policies: 0,
}

export function DemoWalkthrough({ token, consents, onNavigate }: DemoWalkthroughProps) {
  const [counts, setCounts] = useState<JourneyCounts>(EMPTY_COUNTS)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadProgress = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [eventsRes, riskRes, invoicesRes, quotesRes, policiesRes] = await Promise.allSettled([
        getEvents(token),
        getRiskEvents(token),
        getInvoices(token),
        getInsuranceQuotes(token),
        getSimulatedPolicies(token),
      ])

      const unexpectedFailure = [eventsRes, riskRes, invoicesRes, quotesRes, policiesRes].find(
        (result): result is PromiseRejectedResult =>
          result.status === 'rejected' && !(result.reason instanceof ApiError && result.reason.status === 403),
      )
      if (unexpectedFailure) {
        const reason = unexpectedFailure.reason
        setError(reason instanceof Error ? reason.message : 'Could not load demo walkthrough progress.')
      }

      const events = eventsRes.status === 'fulfilled' ? eventsRes.value : []
      const risks = riskRes.status === 'fulfilled' ? riskRes.value : []
      const invoices = invoicesRes.status === 'fulfilled' ? invoicesRes.value : []
      const quotes = quotesRes.status === 'fulfilled' ? quotesRes.value : []
      const policies = policiesRes.status === 'fulfilled' ? policiesRes.value.policies : []

      setCounts({
        events: events.length,
        opportunities: risks.filter(item => item.decision === 'POTENTIAL_RESTOCKING').length,
        confirmedInvoices: invoices.filter(item => item.status === 'CONFIRMED').length,
        totalInvoices: invoices.length,
        savedQuotes: quotes.filter(item => item.status === 'SAVED').length,
        totalQuotes: quotes.length,
        policies: policies.length,
      })
    } finally {
      setLoading(false)
    }
  }, [token])

  useEffect(() => {
    void loadProgress()
  }, [loadProgress])

  const grantedCount = consents.filter(item => item.status === 'granted').length
  const allConsentsGranted = grantedCount === 4

  const steps: Array<{
    number: number
    title: string
    detail: string
    done: boolean
    actionLabel: string
    target: DemoStepView
  }> = [
    {
      number: 1,
      title: 'Merchant identity & consent permissions',
      detail: `${grantedCount} of 4 explicit consents granted. Processing remains blocked until the relevant consent is active.`,
      done: allConsentsGranted,
      actionLabel: 'Manage consents',
      target: 'consent',
    },
    {
      number: 2,
      title: 'Simulated supplier payment event',
      detail: counts.events > 0 ? `${counts.events} synthetic SIMULATOR event(s) recorded.` : 'Create a synthetic supplier transfer (no live payments).',
      done: counts.events > 0,
      actionLabel: 'Open event simulator',
      target: 'simulator',
    },
    {
      number: 3,
      title: 'Deterministic restocking detection',
      detail: counts.opportunities > 0 ? `${counts.opportunities} POTENTIAL_RESTOCKING signal(s) detected.` : 'Evaluate a simulated payment event against deterministic rules.',
      done: counts.opportunities > 0,
      actionLabel: 'View detections',
      target: 'opportunities',
    },
    {
      number: 4,
      title: 'Invoice upload, extraction & confirmation',
      detail: counts.confirmedInvoices > 0
        ? `${counts.confirmedInvoices} confirmed invoice(s) ready (${counts.totalInvoices} uploaded).`
        : counts.totalInvoices > 0
          ? `${counts.totalInvoices} uploaded; review and confirm extracted fields to unlock quotes.`
          : 'Upload a synthetic purchase invoice and confirm extracted fields.',
      done: counts.confirmedInvoices > 0,
      actionLabel: 'Upload invoice',
      target: 'invoice-upload',
    },
    {
      number: 5,
      title: 'Demo insurance product discovery',
      detail: 'Explore versioned ILLUSTRATIVE demo stock and transit products.',
      done: counts.totalQuotes > 0 || counts.policies > 0,
      actionLabel: 'Browse demo products',
      target: 'insurance',
    },
    {
      number: 6,
      title: 'Deterministic eligibility & quote preview',
      detail: counts.savedQuotes > 0
        ? `${counts.savedQuotes} saved indicative quote preview(s) (${counts.totalQuotes} total).`
        : counts.totalQuotes > 0
          ? `${counts.totalQuotes} quote preview(s) created; save an eligible quote to continue.`
          : 'Check eligibility and generate a non-binding indicative quote.',
      done: counts.savedQuotes > 0 || counts.policies > 0,
      actionLabel: 'Preview quote',
      target: 'insurance',
    },
    {
      number: 7,
      title: 'Explicit disclaimer confirmation',
      detail: counts.policies > 0
        ? 'Disclaimer confirmed for simulated continuation.'
        : 'Confirm the DEMO / SIMULATED / NON-BINDING disclaimer before creating a simulated record.',
      done: counts.policies > 0,
      actionLabel: 'Review disclaimer',
      target: 'insurance',
    },
    {
      number: 8,
      title: 'Simulated policy & lifecycle history',
      detail: counts.policies > 0
        ? `${counts.policies} simulated policy record(s) with append-only lifecycle events.`
        : 'Create and inspect a simulated policy record (is_real_policy=false).',
      done: counts.policies > 0,
      actionLabel: 'View simulated policies',
      target: 'insurance',
    },
  ]

  const completedSteps = steps.filter(step => step.done).length

  return (
    <section className="demo-walkthrough" aria-label="End-to-end demo walkthrough">
      <div className="demo-walkthrough-banner" role="note">
        <AlertTriangle size={18} />
        <div>
          <strong>DEMO / SIMULATED / NON-BINDING</strong>
          <p>Synthetic merchant journey only. No real payments, premium collection, insurer integration, or policy issuance.</p>
        </div>
      </div>

      <div className="demo-walkthrough-head">
        <div>
          <p className="date-label">END-TO-END DEMO WALKTHROUGH</p>
          <h2>8-step merchant journey</h2>
          <p className="subtitle">{completedSteps} of {steps.length} stages completed for this merchant.</p>
        </div>
        <button className="outline-button demo-refresh-btn" type="button" onClick={() => void loadProgress()} disabled={loading}>
          <RefreshCw size={15} /> {loading ? 'Refreshing…' : 'Refresh progress'}
        </button>
      </div>

      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}

      <ol className="demo-step-list">
        {steps.map(step => (
          <li key={step.number} className={`demo-step-card ${step.done ? 'done' : ''}`}>
            <div className="demo-step-status" aria-hidden="true">
              {step.done ? <CheckCircle2 size={20} /> : <Circle size={20} />}
            </div>
            <div className="demo-step-body">
              <div className="demo-step-title">
                <span className="demo-step-num">Step {step.number}</span>
                <b>{step.title}</b>
              </div>
              <p>{step.detail}</p>
            </div>
            <button className="text-button grant-button demo-step-action" type="button" onClick={() => onNavigate(step.target)}>
              {step.actionLabel} →
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}
