import type { AIStatus, ConsentRecord, ConsentType, CurrentConsent, EligibilityDecision, EligibilityRequest, EventSummary, EventType, InsuranceProduct, Invoice, InvoiceData, InvoiceExtraction, Merchant, MerchantCreate, MerchantUpdate, PaymentCategory, PaymentEvent, ProtectionAIExplanation, QuotePreview, RestockingAIAnalysis, RestockingSignal, RiskEvent, SimulatedPolicy, SimulatedPolicyEventList, SimulatedPolicyHistory } from '../types/merchant'

const baseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly payload: Record<string, unknown> = {}) { super(message); this.name = 'ApiError' }
}

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: { ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }), Authorization: `Bearer ${token}`, ...init?.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string | Record<string, unknown> } | null
    const detail = body?.detail
    const payload = typeof detail === 'object' && detail ? detail : {}
    const message = typeof detail === 'string' ? detail : typeof payload.message === 'string' ? payload.message : `Request failed (${response.status})`
    throw new ApiError(message, response.status, payload)
  }
  return response.json() as Promise<T>
}

export const getMyProfile = (token: string) => request<Merchant>('/api/v1/merchants/me', token)
export const createProfile = (token: string, payload: MerchantCreate) => request<Merchant>('/api/v1/auth/profile', token, { method: 'POST', body: JSON.stringify(payload) })
export const updateProfile = (token: string, payload: MerchantUpdate) => request<Merchant>('/api/v1/merchants/me', token, { method: 'PATCH', body: JSON.stringify(payload) })
export const getCurrentConsents = (token: string) => request<CurrentConsent[]>('/api/v1/consents/me', token)
export const getConsentHistory = (token: string) => request<ConsentRecord[]>('/api/v1/consents/history', token)
export const grantConsent = (token: string, consentType: ConsentType) => request<ConsentRecord>('/api/v1/consents', token, { method: 'POST', body: JSON.stringify({ consent_type: consentType, consent_text_version: 'v1' }) })
export const revokeConsent = (token: string, consentId: string) => request<ConsentRecord>(`/api/v1/consents/${consentId}/revoke`, token, { method: 'POST' })
export const simulateEvent = (token: string, payload: { event_type: EventType; amount: number; currency: 'INR'; category: PaymentCategory; merchant_reference: string; event_time: string }) => request<PaymentEvent>('/api/v1/events/simulate', token, { method: 'POST', headers: { 'Idempotency-Key': crypto.randomUUID() }, body: JSON.stringify(payload) })
export const evaluateEvent = (token: string, eventId: string) => request<RiskEvent>(`/api/v1/events/${eventId}/evaluate`, token, { method: 'POST' })
export const getEvents = (token: string) => request<PaymentEvent[]>('/api/v1/events', token)
export const getEvent = (token: string, eventId: string) => request<PaymentEvent>(`/api/v1/events/${eventId}`, token)
export const getRiskEvents = (token: string) => request<RiskEvent[]>('/api/v1/risk-events', token)
export const getRiskEvent = (token: string, riskId: string) => request<RiskEvent>(`/api/v1/risk-events/${riskId}`, token)
export const getEventSummary = (token: string) => request<EventSummary>('/api/v1/events/summary', token)
export const getInsuranceProducts = (token: string) => request<InsuranceProduct[]>('/api/v1/insurance/products', token)
export const getInsuranceProduct = (token: string, productId: string) => request<InsuranceProduct>(`/api/v1/insurance/products/${productId}`, token)
export const getInsuranceSignals = (token: string) => request<RestockingSignal[]>('/api/v1/insurance/signals', token)
export const evaluateInsuranceEligibility = (token: string, payload: EligibilityRequest, key = crypto.randomUUID()) => request<EligibilityDecision>('/api/v1/insurance/eligibility/evaluate', token, { method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify(payload) })
export const previewInsuranceQuote = (token: string, payload: EligibilityRequest, key: string = crypto.randomUUID()) => request<QuotePreview>('/api/v1/insurance/quotes/preview', token, { method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify(payload) })
export const getInsuranceQuotes = (token: string) => request<QuotePreview[]>('/api/v1/insurance/quotes', token)
export const getInsuranceQuote = (token: string, quoteId: string) => request<QuotePreview>(`/api/v1/insurance/quotes/${quoteId}`, token)
export const saveInsuranceQuote = (token: string, quoteId: string) => request<QuotePreview>(`/api/v1/insurance/quotes/${quoteId}/save`, token, { method: 'POST' })
export const dismissInsuranceQuote = (token: string, quoteId: string) => request<QuotePreview>(`/api/v1/insurance/quotes/${quoteId}/dismiss`, token, { method: 'POST', body: JSON.stringify({}) })
export const getSimulatedPolicies = (token: string) => request<SimulatedPolicyHistory>('/api/v1/simulations/policies', token)
export const getSimulatedPolicy = (token: string, policyId: string) => request<SimulatedPolicy>(`/api/v1/simulations/policies/${policyId}`, token)
export const createSimulatedPolicy = (token: string, quoteId: string, idempotencyKey: string) => request<SimulatedPolicy>('/api/v1/simulations/policies', token, { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey }, body: JSON.stringify({ quote_id: quoteId, explicit_confirmation: true, disclaimer_version: 'simulation-disclaimer-v1' }) })
export const cancelSimulatedPolicy = (token: string, policyId: string, reason: string) => request<SimulatedPolicy>(`/api/v1/simulations/policies/${policyId}/cancel`, token, { method: 'POST', body: JSON.stringify({ reason }) })
export const getSimulatedPolicyEvents = (token: string, policyId: string) => request<SimulatedPolicyEventList>(`/api/v1/simulations/policies/${policyId}/events`, token)
export const getAIStatus = (token: string) => request<AIStatus>('/api/v1/ai/status', token)
export const analyzeRestockingWithAI = (token: string, paymentEventId: string, invoiceId?: string) => request<RestockingAIAnalysis>('/api/v1/ai/restocking-analysis', token, { method: 'POST', body: JSON.stringify({ payment_event_id: paymentEventId, invoice_id: invoiceId ?? null }) })
export const explainProtectionWithAI = (token: string, quoteId: string) => request<ProtectionAIExplanation>('/api/v1/ai/protection-explanation', token, { method: 'POST', body: JSON.stringify({ quote_id: quoteId }) })

export function uploadInvoice(token: string, file: File, onProgress: (progress: number) => void = () => {}) {
  return new Promise<{ invoice: Invoice; duplicate: boolean }>((resolve, reject) => {
    const form = new FormData(); form.append('file', file)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${baseUrl}/api/v1/invoices/upload`)
    xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    xhr.upload.onprogress = event => { if (event.lengthComputable) onProgress(Math.round(event.loaded / event.total * 100)) }
    xhr.onerror = () => reject(new ApiError('Could not reach the invoice service.', 0))
    xhr.onload = () => {
      const body = JSON.parse(xhr.responseText || 'null') as { invoice?: Invoice; duplicate?: boolean; detail?: string | Record<string, unknown> } | null
      if (xhr.status < 200 || xhr.status >= 300 || !body?.invoice) {
        const detail = body?.detail
        const payload = typeof detail === 'object' && detail ? detail : {}
        const message = typeof detail === 'string' ? detail : typeof payload.message === 'string' ? payload.message : `Request failed (${xhr.status})`
        reject(new ApiError(message, xhr.status, payload)); return
      }
      resolve({ invoice: body.invoice, duplicate: Boolean(body.duplicate) })
    }
    xhr.send(form)
  })
}
export const getInvoices = (token: string) => request<Invoice[]>('/api/v1/invoices', token)
export const getInvoice = (token: string, invoiceId: string) => request<Invoice>(`/api/v1/invoices/${invoiceId}`, token)
export const processInvoice = (token: string, invoiceId: string) => request<Invoice>(`/api/v1/invoices/${invoiceId}/process`, token, { method: 'POST' })
export const getInvoiceExtraction = (token: string, invoiceId: string) => request<InvoiceExtraction>(`/api/v1/invoices/${invoiceId}/extraction`, token)
export const reviewInvoice = (token: string, invoiceId: string, payload: InvoiceData) => request<Invoice>(`/api/v1/invoices/${invoiceId}/review`, token, { method: 'PATCH', body: JSON.stringify(payload) })
export const confirmInvoice = (token: string, invoiceId: string) => request<Invoice>(`/api/v1/invoices/${invoiceId}/confirm`, token, { method: 'POST' })
export const rejectInvoice = (token: string, invoiceId: string, reason: string) => request<Invoice>(`/api/v1/invoices/${invoiceId}/reject`, token, { method: 'POST', body: JSON.stringify({ reason }) })
export async function downloadInvoiceFile(token: string, invoiceId: string) {
  const response = await fetch(`${baseUrl}/api/v1/invoices/${invoiceId}/file`, { headers: { Authorization: `Bearer ${token}` } })
  if (!response.ok) throw new ApiError(`Request failed (${response.status})`, response.status)
  return response.blob()
}
