import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Cpu, RefreshCw, Sparkles } from 'lucide-react'
import { getAIStatus } from '../services/api'
import type { AIStatus } from '../types/merchant'
import { StatusBadge } from './ui'

export function AIStatusCard({ token, compact = false }: { token: string; compact?: boolean }) {
  const [status, setStatus] = useState<AIStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const refresh = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setStatus(await getAIStatus(token))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not check AI service status.')
    } finally {
      setLoading(false)
    }
  }, [token])

  useEffect(() => {
    void refresh()
  }, [refresh])

  if (loading && !status) {
    return (
      <section className="ai-status-card" aria-label="AI service status">
        <span className="ai-status-loading">Checking AI service readiness…</span>
      </section>
    )
  }

  if (error && !status) {
    return (
      <section className="ai-status-card ai-status-unavailable" aria-label="AI service status">
        <div className="ai-status-head">
          <div>
            <StatusBadge tone="danger">AI STATUS UNKNOWN</StatusBadge>
            <h3>AI readiness check failed</h3>
          </div>
          <button className="outline-button" type="button" onClick={() => void refresh()}>
            <RefreshCw size={14} /> Retry
          </button>
        </div>
        <p role="alert">{error}</p>
      </section>
    )
  }

  if (!status) return null

  const tone = !status.available ? 'danger' : status.is_simulated || status.status_label === 'CONFIGURED_UNVERIFIED' ? 'warning' : 'success'
  const modeLabel = status.is_simulated ? 'SIMULATED DEMO MODE' : status.status_label === 'CONFIGURED_UNVERIFIED' ? 'REAL AI · UNVERIFIED' : 'REAL AI MODE'

  return (
    <section
      className={`ai-status-card ${!status.available ? 'ai-status-unavailable' : ''}`}
      aria-label="AI service status"
    >
      <div className="ai-status-head">
        <div className="ai-status-title">
          <span className="ai-status-icon" aria-hidden="true">
            {status.available ? <Sparkles size={18} /> : <AlertTriangle size={18} />}
          </span>
          <div>
            <div className="ai-status-badges">
              <StatusBadge tone={tone}>{status.status_label}</StatusBadge>
              <StatusBadge tone={status.is_simulated ? 'warning' : 'info'}>{modeLabel}</StatusBadge>
            </div>
            <h3>{status.available ? 'AI Engine Status' : 'AI Service Unavailable'}</h3>
          </div>
        </div>
        <button className="outline-button" type="button" onClick={() => void refresh()} disabled={loading}>
          <RefreshCw size={14} /> {loading ? 'Checking…' : 'Check AI'}
        </button>
      </div>

      <p className="ai-status-reason">{status.reason}</p>

      {!status.available && (
        <div className="ai-unavailable-guidance" role="alert">
          <strong>AI-dependent processing is blocked</strong>
          <p>
            Invoice extraction, AI restocking analysis, and AI protection explanations require a healthy configured AI
            provider. Configure <code>OPENAI_API_KEY</code> and <code>INVOICE_EXTRACTION_MODEL</code> (or enable explicit
            local demo mode) and retry. Account, consent, and saved history remain accessible.
          </p>
        </div>
      )}

      {!compact && (
        <dl className="ai-status-meta">
          <div>
            <dt>
              <Cpu size={12} aria-hidden="true" /> Provider
            </dt>
            <dd>
              {status.provider} · {status.model}
            </dd>
          </div>
          <div>
            <dt>Last successful AI call</dt>
            <dd>{status.last_success_at ? new Date(status.last_success_at).toLocaleString() : 'None yet'}</dd>
          </div>
          {status.fallback_enabled && (
            <div>
              <dt>Fallback provider</dt>
              <dd>
                {status.fallback_provider ?? 'GEMINI'} · {status.fallback_model ?? 'gemini-2.5-flash'} (
                {status.fallback_available ? 'configured' : status.fallback_reason ?? 'unavailable'})
              </dd>
            </div>
          )}
        </dl>
      )}
    </section>
  )
}
