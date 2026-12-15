import type { ConsentRecord, ConsentType, CurrentConsent, Merchant, MerchantCreate, MerchantUpdate } from '../types/merchant'

const baseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); this.name = 'ApiError' }
}

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}`, ...init?.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new ApiError(body?.detail ?? `Request failed (${response.status})`, response.status)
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
