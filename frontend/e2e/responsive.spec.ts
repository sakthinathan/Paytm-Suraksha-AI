import { expect, test } from '@playwright/test'

const merchant = {
  id: '00000000-0000-4000-8000-000000000001',
  owner_name: 'Asha Rao', business_name: 'Asha Stores', business_type: 'retail',
  phone: '9876543210', email: 'asha@example.com', preferred_language: 'en',
  city: 'Chennai', state: 'Tamil Nadu', created_at: '2026-01-01T00:00:00Z',
}

test('auth, navigation, key screens and responsive layouts', async ({ page }, testInfo) => {
  await page.setViewportSize(testInfo.project.name === 'mobile' ? { width: 390, height: 844 }
    : testInfo.project.name === 'tablet' ? { width: 768, height: 1024 }
      : { width: 1280, height: 900 })

  let hasProfile = false
  const corsHeaders = {
    'access-control-allow-origin': 'http://127.0.0.1:4173',
    'access-control-allow-methods': 'GET, POST, PATCH, OPTIONS',
    'access-control-allow-headers': 'authorization, content-type, idempotency-key',
  }
  await page.route('http://localhost:8000/api/v1/**', async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (request.method() === 'OPTIONS') {
      await route.fulfill({ status: 204, headers: corsHeaders })
    } else if (path === '/api/v1/auth/me') {
      await route.fulfill({ json: { user_id: '00000000-0000-4000-8000-000000000001', email: null, role: 'MERCHANT', has_merchant_profile: hasProfile, has_consumer_profile: false }, headers: corsHeaders })
    } else if (path === '/api/v1/auth/profile' && request.method() === 'POST') {
      hasProfile = true
      await route.fulfill({ json: merchant, status: 201, headers: corsHeaders })
    } else if (path === '/api/v1/merchants/me' && !hasProfile) {
      await route.fulfill({ json: { detail: 'Merchant profile not found.' }, status: 404, headers: corsHeaders })
    } else if (path === '/api/v1/merchants/me') {
      await route.fulfill({ json: merchant, headers: corsHeaders })
    } else if (path === '/api/v1/consents/me') {
      await route.fulfill({ json: ['payment_event_processing', 'restocking_detection', 'invoice_processing', 'insurance_offer_notifications'].map(consent_type => ({ consent_type, purpose: 'Demo purpose', status: 'not_granted', current_record: null })), headers: corsHeaders })
    } else if (path === '/api/v1/simulations/policies') {
      await route.fulfill({ json: { policies: [] }, headers: corsHeaders })
    } else {
      await route.fulfill({ json: [], headers: corsHeaders })
    }
  })

  await page.goto('/login')
  await expect(page.getByRole('button', { name: 'Create account' })).toBeVisible()
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: /Start with/ })).toBeVisible()
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'Continue with local demo identity' }).click()
  await page.getByLabel('Owner name').fill('Asha Rao')
  await page.getByLabel('Business name').fill('Asha Stores')
  await page.getByLabel('Phone').fill('9876543210')
  await page.getByRole('button', { name: 'Create merchant profile' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, Asha' })).toBeVisible()

  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/task007-desktop.png', fullPage: true })
  } else if (testInfo.project.name === 'tablet') {
    await page.screenshot({ path: '../docs/screenshots/task007-tablet.png', fullPage: true })
  } else {
    await page.screenshot({ path: '../docs/screenshots/task007-mobile.png', fullPage: true })
  }

  const screens = [
    ['Consent preferences', 'Consent preferences'], ['Consent history', 'Consent history'],
    ['Event simulator', 'Payment event simulator'], ['Event history', 'Event history'],
    ['Detection history', 'Restocking detection history'], ['Upload invoice', 'Upload invoice'],
    ['Invoice history', 'Invoice history'], ['Product catalogue & quotes', 'Insurance discovery'],
  ]
  for (const [navigation, heading] of screens) {
    if (testInfo.project.name !== 'desktop') {
      await page.getByRole('button', { name: 'Open navigation' }).click()
    }
    await page.getByRole('button', { name: navigation, exact: true }).click()
    await expect(page.locator('.topbar-title b')).toHaveText(heading)
    const dimensions = await page.evaluate(() => ({
      documentWidth: document.documentElement.scrollWidth,
      viewportWidth: document.documentElement.clientWidth,
    }))
    expect(dimensions.documentWidth).toBeLessThanOrEqual(dimensions.viewportWidth)
  }

  await expect(page.locator('.topbar-title b')).toHaveText('Insurance discovery')
  await expect(page.getByText('No active demo products are available.')).toBeVisible()
  await page.getByRole('tab', { name: 'Quote preview history' }).click()
  await expect(page.getByText('No quote previews saved yet.')).toBeVisible()
  await page.getByRole('tab', { name: 'Simulated policies' }).click()
  await expect(page.getByText('No simulated policy records match this status.')).toBeVisible()
})
