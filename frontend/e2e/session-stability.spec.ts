import { expect, test } from '@playwright/test'

const CORS_HEADERS = {
  'access-control-allow-origin': 'http://127.0.0.1:4173',
  'access-control-allow-methods': 'GET, POST, PATCH, OPTIONS',
  'access-control-allow-headers': 'authorization, content-type, idempotency-key',
}

test('tab visibility switching preserves active page without Loading secure session', async ({ page }) => {
  let authMeCalls = 0
  let profileCalls = 0
  let consentCalls = 0

  await page.route('http://localhost:8000/**', async route => {
    const req = route.request()
    const path = new URL(req.url()).pathname
    const respond = (body: unknown, status = 200) =>
      route.fulfill({ status, headers: { ...CORS_HEADERS, 'content-type': 'application/json' }, body: JSON.stringify(body) })
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: CORS_HEADERS })
    if (path === '/api/v1/auth/me') {
      authMeCalls += 1
      return respond({ user_id: '00000000-0000-4000-8000-000000000001', email: null, role: 'MERCHANT', has_merchant_profile: true, has_consumer_profile: false })
    }
    if (path === '/api/v1/merchants/me') {
      profileCalls += 1
      return respond({ id: 'm-1', owner_name: 'Asha Rao', business_name: 'Asha Stores', business_type: 'retail', phone: '9000000801', email: null, preferred_language: 'en', city: 'Bengaluru', state: 'KA', created_at: '2026-12-16T00:00:00Z' })
    }
    if (path === '/api/v1/consents/me') {
      consentCalls += 1
      return respond([])
    }
    if (path === '/api/v1/ai/status') {
      return respond({ mode: 'simulated', provider: 'MOCK_PROVIDER', model: 'simulated-demo-v1', available: true, status_label: 'SIMULATED_DEMO', reason: 'Simulated', is_simulated: true, last_success_at: null, last_error_at: null, last_error: null })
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

  await page.goto('/merchant/invoice-history')
  await expect(page.getByRole('heading', { name: 'Invoice history' })).toBeVisible()
  const beforeAuth = authMeCalls
  const beforeProfile = profileCalls
  const beforeConsent = consentCalls

  // Simulate repeated Chrome tab switches and pagehide/pageshow
  await page.evaluate(() => {
    for (let i = 0; i < 3; i += 1) {
      document.dispatchEvent(new Event('visibilitychange'))
      window.dispatchEvent(new Event('blur'))
      window.dispatchEvent(new Event('focus'))
      window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))
    }
  })

  await expect(page.getByText('Loading secure session…')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Invoice history' })).toBeVisible()
  expect(authMeCalls).toBe(beforeAuth)
  expect(profileCalls).toBe(beforeProfile)
  expect(consentCalls).toBe(beforeConsent)

  // Genuine reload restores the exact route
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Invoice history' })).toBeVisible()
  expect(new URL(page.url()).pathname).toBe('/merchant/invoice-history')
})

test('registration portal selection explains Merchant and Consumer Phase 2 without overflow', async ({ page }) => {
  await page.goto('/register')
  await expect(page.getByRole('radio', { name: 'Merchant Portal' })).toBeVisible()
  await expect(page.getByText('Primary hackathon demo experience')).toBeVisible()
  await expect(page.getByText('For shop owners, kirana stores and small businesses.')).toBeVisible()
  await expect(page.getByRole('radio', { name: 'Consumer Portal (Phase 2)' })).toBeVisible()
  await expect(page.getByText('Future roadmap')).toBeVisible()
  await expect(page.getByText('For individuals and families exploring protection information.')).toBeVisible()

  const dims = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }))
  expect(dims.scrollWidth).toBeLessThanOrEqual(dims.clientWidth)
})
