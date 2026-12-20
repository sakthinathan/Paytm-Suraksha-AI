import { useState, type FormEvent } from 'react'
import { Bot, Send, Sparkles } from 'lucide-react'
import { askMerchantAssistant } from '../services/api'
import type { AssistantAnswer } from '../types/merchant'
import { BrandLockup } from './BrandLockup'
import { DemoDisclaimerBanner, ErrorState, LoadingState, StatusBadge } from './ui'

const QUICK_PROMPTS = [
  'What types of insurance might suit my shop?',
  'Why are you recommending stock protection?',
  'What does Merchant Stock Protection cover and exclude?',
  'How is my illustrative premium calculated?',
  'What is the difference between stock protection and business interruption?',
]

const LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'ta', label: 'தமிழ் (Tamil)' },
  { code: 'hi', label: 'हिन्दी (Hindi)' },
  { code: 'kn', label: 'ಕನ್ನಡ (Kannada)' },
  { code: 'ml', label: 'മലയാളം (Malayalam)' },
  { code: 'te', label: 'తెలుగు (Telugu)' },
]

export type AssistantHistoryItem = { question: string; response: AssistantAnswer }

export function MerchantAssistant({
  token,
  history: controlledHistory,
  onHistoryChange,
}: {
  token: string
  history?: AssistantHistoryItem[]
  onHistoryChange?: (next: AssistantHistoryItem[]) => void
}) {
  const [question, setQuestion] = useState('')
  const [language, setLanguage] = useState('en')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [localHistory, setLocalHistory] = useState<AssistantHistoryItem[]>([])
  const history = controlledHistory ?? localHistory

  async function submitQuestion(text: string) {
    const trimmed = text.trim()
    if (trimmed.length < 2) return
    setBusy(true)
    setError('')
    try {
      const response = await askMerchantAssistant(token, trimmed, language)
      const next = [{ question: trimmed, response }, ...history]
      if (onHistoryChange) {
        onHistoryChange(next)
      } else {
        setLocalHistory(next)
      }
      setQuestion('')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to reach Merchant AI Assistant.')
    } finally {
      setBusy(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submitQuestion(question)
  }

  return (
    <div className="assistant-stack">
      <section className="panel-card">
        <div className="panel-head">
          <div>
            <BrandLockup subtitle="MERCHANT AI ASSISTANT · DATA NOVA" tone="light" />
            <h3 style={{ marginTop: 12 }}>Ask about your invoices, restocking signals, quotes, and consent</h3>
          </div>
          <StatusBadge tone="info">
            <Bot size={14} /> Context-Grounded
          </StatusBadge>
        </div>

        <p className="muted">
          Answers are grounded strictly in your authenticated merchant profile, consented events, confirmed invoices,
          and approved demo product catalogue.
        </p>

        <div className="prompt-chips" role="group" aria-label="Suggested questions">
          {QUICK_PROMPTS.map(prompt => (
            <button
              key={prompt}
              type="button"
              className="prompt-chip"
              disabled={busy}
              onClick={() => void submitQuestion(prompt)}
            >
              <Sparkles size={13} /> {prompt}
            </button>
          ))}
        </div>

        <form className="assistant-form" onSubmit={handleSubmit}>
          <label className="sr-only" htmlFor="assistant-language-select">
            Response language
          </label>
          <select
            id="assistant-language-select"
            aria-label="Response language"
            value={language}
            onChange={e => setLanguage(e.target.value)}
          >
            {LANGUAGES.map(lang => (
              <option key={lang.code} value={lang.code}>
                {lang.label}
              </option>
            ))}
          </select>
          <label className="sr-only" htmlFor="merchant-assistant-input">
            Ask a question
          </label>
          <input
            id="merchant-assistant-input"
            type="text"
            value={question}
            onChange={e => setQuestion(e.target.value)}
            placeholder="Ask about your invoices, restocking signals, quote terms, or consent..."
            minLength={2}
            maxLength={1000}
            required
          />
          <button type="submit" className="btn-primary" disabled={busy || question.trim().length < 2}>
            <Send size={16} /> {busy ? 'Analyzing…' : 'Ask AI'}
          </button>
        </form>

        {busy ? <LoadingState label="Generating grounded AI response…" /> : null}
        {error ? (
          <ErrorState
            message={error}
            actionLabel={question.trim().length >= 2 ? 'Retry' : undefined}
            onAction={question.trim().length >= 2 ? () => void submitQuestion(question) : undefined}
          />
        ) : null}
      </section>

      {history.map((item, idx) => (
        <article className="panel-card assistant-answer-card" key={`${idx}-${item.question}`}>
          <div className="panel-head">
            <div>
              <span className="eyebrow">YOUR QUESTION</span>
              <h4>{item.question}</h4>
            </div>
            <StatusBadge tone={item.response.is_simulated ? 'warning' : 'success'}>
              {item.response.is_simulated ? 'SIMULATED AI' : 'Real AI'} · {item.response.model}
            </StatusBadge>
          </div>
          <p className="assistant-answer-text">{item.response.answer}</p>

          {item.response.abstained && (
            <div className="invoice-warning" role="status">
              No authorized catalogue or guide document matched this query directly — abstaining from policy-wording claims.
            </div>
          )}

          {item.response.citations && item.response.citations.length > 0 && (
            <div className="invoice-source-note">
              <b>Document citations (RAG):</b>{' '}
              {item.response.citations.map(c => `${c.title} · ${c.section} (${c.version})`).join(' | ')}
            </div>
          )}

          {item.response.untranslated_terms && item.response.untranslated_terms.length > 0 && (
            <div className="invoice-source-note">
              <b>Untranslated legal / catalogue terms preserved:</b>{' '}
              {item.response.untranslated_terms.join(', ')}
            </div>
          )}

          <div className="assistant-meta-grid">
            <div>
              <h5>Grounded Facts</h5>
              <ul>
                {item.response.grounded_facts.map(fact => (
                  <li key={fact}>{fact}</li>
                ))}
              </ul>
            </div>
            <div>
              <h5>Uncertainty &amp; Missing Info</h5>
              <ul>
                {item.response.uncertainty_notes.map(note => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </div>
            <div>
              <h5>Suggested Next Steps</h5>
              <ul>
                {item.response.suggested_next_steps.map(step => (
                  <li key={step}>{step}</li>
                ))}
              </ul>
            </div>
          </div>

          <DemoDisclaimerBanner title="AI DISCLAIMER · NON-BINDING" message={item.response.disclaimer} />
        </article>
      ))}
    </div>
  )
}
