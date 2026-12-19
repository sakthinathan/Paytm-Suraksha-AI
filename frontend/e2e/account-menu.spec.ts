import { expect, test } from '@playwright/test'

const CORS_HEADERS = {
  'access-control-allow-origin': 'http://127.0.0.1:4173',
  'access-control-allow-methods': 'GET, POST, PATCH, OPTIONS',
  'access-control-allow-headers': 'authorization, content-type, idempotency-key',
}

test('account menu dropdown, profile, settings, help, and screenshots', async ({ page }, testInfo) => {
  await page.route('http://localhost:8000/**', async route => {
    const req = route.request()
    const path = new URL(req.url()).pathname
    const respond = (body: unknown, status = 200) =>
      route.fulfill({ status, headers: { ...CORS_HEADERS, 'content-type': 'application/json' }, body: JSON.stringify(body) })
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: CORS_HEADERS })
    if (path === '/api/v1/auth/me') {
      return respond({ user_id: '00000000-0000-4000-8000-000000000001', email: 'asha@example.invalid', role: 'MERCHANT', has_merchant_profile: true, has_consumer_profile: false })
    }
    if (path === '/api/v1/merchants/me') {
      return respond({
        id: 'm-1',
        owner_name: 'Asha Rao',
        business_name: 'Demo Kirana Mart [DEMO]',
        business_type: 'retail',
        phone: '9000000801',
        email: 'asha@example.invalid',
        preferred_language: 'en',
        city: 'Bengaluru',
        state: 'Karnataka',
        created_at: '2026-12-16T00:00:00Z',
      })
    }
    if (path === '/api/v1/consents/me') return respond([])
    if (path === '/api/v1/ai/status') {
      return respond({ mode: 'simulated', provider: 'MOCK_PROVIDER', model: 'simulated-demo-v1', available: true, status_label: 'SIMULATED_DEMO', reason: 'Simulated demo mode', is_simulated: true, last_success_at: null, last_error_at: null, last_error: null })
    }
    if (path === '/api/v1/simulations/policies') {
      return respond({ policy_status: 'SIMULATED_POLICY_HISTORY', simulation: true, is_real_policy: false, coverage_is_active: false, policies: [] })
    }
    return respond([])
  })

  await page.addInitScript(() => {
    localStorage.setItem(
      'suraksha-dev-session',
      JSON.stringify({ accessToken: 'dev:00000000-0000-4000-8000-000000000001', userId: '00000000-0000-4000-8000-000000000001', isLocal: true, role: 'MERCHANT' }),
    )
  })

  await page.goto('/merchant')
  await expect(page.getByRole('heading', { name: 'Welcome, Asha' })).toBeVisible()

  const menuTrigger = page.getByRole('button', { name: 'Account menu' })
  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/account-menu-closed.png', fullPage: false })
  }

  await menuTrigger.click()
  await expect(page.getByRole('menu', { name: 'Account actions' })).toBeVisible()
  await expect(page.getByRole('menuitem', { name: 'View Profile' })).toBeVisible()
  await expect(page.getByRole('menuitem', { name: 'Settings' })).toBeVisible()
  await expect(page.getByRole('menuitem', { name: 'Help & Support' })).toBeVisible()
  await expect(page.getByRole('menuitem', { name: 'Sign Out' })).toBeVisible()

  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/account-menu-open.png', fullPage: false })
  } else if (testInfo.project.name === 'mobile') {
    await page.screenshot({ path: '../docs/screenshots/account-menu-mobile.png', fullPage: false })
  }

  await page.getByRole('menuitem', { name: 'View Profile' }).click()
  await expect(page.getByRole('heading', { name: 'Merchant profile' })).toBeVisible()
  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/account-profile-page.png', fullPage: true })
  }

  await menuTrigger.click()
  await page.getByRole('menuitem', { name: 'Settings' }).click()
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible()
  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/account-settings-page.png', fullPage: true })
  }

  await menuTrigger.click()
  await page.getByRole('menuitem', { name: 'Help & Support' }).click()
  await expect(page.getByRole('heading', { name: 'Help & Support' })).toBeVisible()
  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/account-help-page.png', fullPage: true })
  }

  const dims = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }))
  expect(dims.scrollWidth).toBeLessThanOrEqual(dims.clientWidth)
})
