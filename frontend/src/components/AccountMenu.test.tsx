import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { AccountMenu } from './AccountMenu'

describe('AccountMenu', () => {
  it('opens on click, displays identity and menu items, and invokes actions', () => {
    const onViewProfile = vi.fn()
    const onSettings = vi.fn()
    const onHelp = vi.fn()
    const onSignOut = vi.fn()

    render(
      <AccountMenu
        initials="AR"
        displayName="Asha Rao"
        businessName="Asha Kirana Stores"
        role="Merchant"
        onViewProfile={onViewProfile}
        onSettings={onSettings}
        onHelp={onHelp}
        onSignOut={onSignOut}
      />,
    )

    const trigger = screen.getByRole('button', { name: 'Account menu' })
    expect(trigger.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByRole('menu')).toBeNull()

    fireEvent.click(trigger)
    expect(trigger.getAttribute('aria-expanded')).toBe('true')
    expect(screen.getByText('Asha Rao')).toBeTruthy()
    expect(screen.getByText('Asha Kirana Stores')).toBeTruthy()
    expect(screen.getByText('Merchant')).toBeTruthy()

    fireEvent.click(screen.getByRole('menuitem', { name: 'View Profile' }))
    expect(onViewProfile).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('menu')).toBeNull()

    fireEvent.click(trigger)
    fireEvent.click(screen.getByRole('menuitem', { name: 'Settings' }))
    expect(onSettings).toHaveBeenCalledTimes(1)

    fireEvent.click(trigger)
    fireEvent.click(screen.getByRole('menuitem', { name: 'Help & Support' }))
    expect(onHelp).toHaveBeenCalledTimes(1)

    fireEvent.click(trigger)
    fireEvent.click(screen.getByRole('menuitem', { name: 'Sign Out' }))
    expect(onSignOut).toHaveBeenCalledTimes(1)
  })

  it('closes on Escape and restores focus to trigger', () => {
    render(
      <AccountMenu
        initials="C"
        displayName="Consumer User"
        role="Consumer"
        onViewProfile={vi.fn()}
        onSettings={vi.fn()}
        onHelp={vi.fn()}
        onSignOut={vi.fn()}
      />,
    )
    const trigger = screen.getByRole('button', { name: 'Account menu' })
    fireEvent.click(trigger)
    expect(screen.getByRole('menu')).toBeTruthy()

    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('menu')).toBeNull()
    expect(document.activeElement).toBe(trigger)
  })

  it('closes on outside click', () => {
    render(
      <div>
        <button type="button">Outside</button>
        <AccountMenu
          initials="A"
          displayName="Admin Operator"
          role="Admin"
          onViewProfile={vi.fn()}
          onSettings={vi.fn()}
          onHelp={vi.fn()}
          onSignOut={vi.fn()}
        />
      </div>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }))
    expect(screen.getByRole('menu')).toBeTruthy()

    fireEvent.mouseDown(screen.getByRole('button', { name: 'Outside' }))
    expect(screen.queryByRole('menu')).toBeNull()
  })
})
