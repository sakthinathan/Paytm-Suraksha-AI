import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ComponentProps } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { AuthScreen } from './AuthScreen'
import type { AuthSession } from '../services/auth'

const session: AuthSession = { accessToken: 'test-token', userId: 'merchant-user', isLocal: false }

function props(overrides: Partial<ComponentProps<typeof AuthScreen>> = {}) {
  return {
    supabaseAvailable: true,
    devAuthEnabled: false,
    onLogin: vi.fn().mockResolvedValue(session),
    onRegister: vi.fn().mockResolvedValue(session),
    onDevLogin: vi.fn().mockResolvedValue({ ...session, isLocal: true }),
    onAuthenticated: vi.fn(),
    ...overrides,
  }
}

describe('AuthScreen', () => {
  it('submits Supabase login credentials and establishes the returned session', async () => {
    const p = props()
    render(<AuthScreen {...p}/> )
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'merchant@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'example-password' } })
    fireEvent.click(screen.getByRole('button', { name: /sign in securely/i }))
    await waitFor(() => expect(p.onLogin).toHaveBeenCalledWith('merchant@example.com', 'example-password'))
    expect(p.onAuthenticated).toHaveBeenCalledWith(session)
  })

  it('shows account creation and calls the registration handler', async () => {
    const p = props()
    render(<AuthScreen {...p}/> )
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'new@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'long-password' } })
    fireEvent.click(screen.getAllByRole('button', { name: 'Create account' })[1])
    await waitFor(() => expect(p.onRegister).toHaveBeenCalledWith('new@example.com', 'long-password', 'MERCHANT'))
    expect(p.onAuthenticated).toHaveBeenCalledWith(session)
  })

  it('exposes local identity only when explicitly enabled', () => {
    const p = props({ supabaseAvailable: false, devAuthEnabled: true })
    render(<AuthScreen {...p}/> )
    expect(screen.getByText('LOCAL DEVELOPMENT ONLY')).toBeTruthy()
    expect(screen.getByRole('button', { name: /local demo identity/i })).toBeTruthy()
  })
})
