import type { ConsentRecord, ConsentType, CurrentConsent, EventSummary, EventType, Merchant, MerchantCreate, MerchantUpdate, PaymentCategory, PaymentEvent, RiskEvent } from '../types/merchant'

const baseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly payload: Record<string, unknown> = {}) { super(message); this.name = 'ApiError' }
}

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}`, ...init?.headers },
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
