import { render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { AIStatusCard } from './AIStatusCard'
import * as api from '../services/api'

describe('AIStatusCard', () => {
  it('renders REAL AI MODE ready state', async () => {
    vi.spyOn(api, 'getAIStatus').mockResolvedValue({
      mode: 'real',
      provider: 'OPENAI_RESPONSES',
      model: 'gpt-4o-mini',
      available: true,
      status_label: 'READY',
      reason: 'OpenAI provider configured and ready.',
      is_simulated: false,
      last_success_at: '2026-12-18T10:00:00Z',
      last_error_at: null,
      last_error: null,
    })

    render(<AIStatusCard token="token" />)
    expect(await screen.findByText('READY')).toBeTruthy()
    expect(screen.getByText('REAL AI MODE')).toBeTruthy()
    expect(screen.getByText(/OPENAI_RESPONSES/)).toBeTruthy()
  })

  it('renders clear unavailable state when real AI is disconnected', async () => {
    vi.spyOn(api, 'getAIStatus').mockResolvedValue({
      mode: 'real',
      provider: 'OPENAI_RESPONSES',
      model: 'gpt-4o-mini',
      available: false,
      status_label: 'UNAVAILABLE',
      reason: 'OPENAI_API_KEY is not configured.',
      is_simulated: false,
      last_success_at: null,
      last_error_at: null,
      last_error: null,
    })

    render(<AIStatusCard token="token" />)
    await waitFor(() => expect(screen.getByText('AI Service Unavailable')).toBeTruthy())
    expect(screen.getByText('AI-dependent processing is blocked')).toBeTruthy()
  })
})
