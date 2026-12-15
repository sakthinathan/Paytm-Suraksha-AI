import type { Merchant, MerchantCreate } from '../types/merchant'

const baseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(body?.detail ?? `Request failed (${response.status})`)
  }
  return response.json() as Promise<T>
}

export const createMerchant = (payload: MerchantCreate) =>
  request<Merchant>('/api/v1/merchants', { method: 'POST', body: JSON.stringify(payload) })

export const getMerchant = (id: string) => request<Merchant>(`/api/v1/merchants/${id}`)
