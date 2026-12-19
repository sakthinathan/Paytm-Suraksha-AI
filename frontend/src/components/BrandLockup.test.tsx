import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { BrandLockup } from './BrandLockup'

describe('BrandLockup', () => {
  it('renders the wordmark, default subtitle, brand colors, and aria-hidden SVG', () => {
    const { container } = render(<BrandLockup />)
    expect(screen.getByText('Paytm')).toBeTruthy()
    expect(screen.getByText('Suraksh')).toBeTruthy()
    expect(screen.getByText('(AI)')).toBeTruthy()
    expect(screen.getByText('BUILD FOR INDIA · TEAM DATA NOVA')).toBeTruthy()

    const svg = container.querySelector('svg')
    expect(svg).toBeTruthy()
    expect(svg?.getAttribute('aria-hidden')).toBe('true')
    expect(container.innerHTML).toContain('#002970')
    expect(container.innerHTML).toContain('#00BAF2')
  })

  it('supports a custom subtitle and includes light/dark theme classes', () => {
    const { container } = render(<BrandLockup subtitle="MERCHANT AI ASSISTANT" />)
    expect(screen.getByText('MERCHANT AI ASSISTANT')).toBeTruthy()
    expect(container.innerHTML).toContain('dark:bg-white/10')
    expect(container.innerHTML).toContain('dark:text-white')
    expect(container.innerHTML).toContain('dark:text-slate-300')
    expect(container.innerHTML).toContain('dark:text-slate-400')
  })

  it('uses explicit readable light-surface colors when tone is light (no dark overrides)', () => {
    const { container } = render(<BrandLockup tone="light" />)
    expect(container.innerHTML).toContain('text-[#002970]')
    expect(container.innerHTML).toContain('text-[#334155]')
    expect(container.innerHTML).toContain('text-[#00BAF2]')
    expect(container.innerHTML).toContain('text-[#64748B]')
    expect(container.innerHTML).not.toContain('dark:text-white')
    expect(container.innerHTML).not.toContain('dark:text-slate-300')
    expect(container.innerHTML).not.toContain('dark:text-slate-400')
  })
})
