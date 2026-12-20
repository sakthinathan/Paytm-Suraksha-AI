import { expect, test, type Page, type TestInfo } from '@playwright/test'

const CORS_HEADERS = {
  'access-control-allow-origin': 'http://127.0.0.1:4173',
  'access-control-allow-methods': 'GET, POST, PATCH, OPTIONS',
  'access-control-allow-headers': 'authorization, content-type, idempotency-key',
}

const DEMO_MERCHANT = {
  id: '00000000-0000-4000-8000-000000000801',
  owner_name: 'Asha Rao',
  business_name: 'Demo Kirana Mart [DEMO]',
  business_type: 'retail',
  phone: '9000000801',
  email: 'demo@suraksha.example.invalid',
  preferred_language: 'en',
  city: 'Bengaluru',
  state: 'Karnataka',
  created_at: '2026-12-16T00:00:00Z',
}

const DEMO_PRODUCT = {
  product_id: '00000000-0000-4000-8000-000000000601',
  product_version_id: '00000000-0000-4000-8000-000000000611',
  product_code: 'DEMO-STOCK-PROTECT',
  version: '1.0',
  name: 'Demo Stock Protect [ILLUSTRATIVE]',
  description: 'Illustrative demo stock protection product.',
  category: 'inventory_stock',
  demo_status: 'ILLUSTRATIVE',
  coverage_description: 'Simulated demo coverage description only.',
  covered_risks: ['Synthetic fire/damage scenario'],
  exclusions: ['Real claims excluded (demo only)'],
  sum_insured_min: '1000.00',
  sum_insured_max: '500000.00',
  deductible: '500.00',
  requires_restocking_signal: false,
  eligibility_configuration: { requires_restocking_signal: false },
  effective_from: '2026-01-01T00:00:00Z',
  effective_until: null,
  active: true,
}

async function navigateTo(page: Page, testInfo: TestInfo, navName: string) {
  if (testInfo.project.name !== 'desktop') {
    await page.getByRole('button', { name: 'Open navigation' }).click()
  }
  await page.getByRole('complementary').getByRole('button', { name: navName, exact: true }).click()
}

test('complete 8-step end-to-end merchant demo journey', async ({ page }, testInfo) => {
  await page.setViewportSize(
    testInfo.project.name === 'mobile'
      ? { width: 390, height: 844 }
      : testInfo.project.name === 'tablet'
        ? { width: 768, height: 1024 }
        : { width: 1280, height: 900 },
  )

  // Isolated per-test synthetic state (cleaned up automatically when test exits)
  let hasProfile = false
  const grantedConsents = new Set<string>()
  const consentHistory: Array<Record<string, unknown>> = []
  const events: Array<Record<string, unknown>> = []
  const risks: Array<Record<string, unknown>> = []
  const invoices: Array<Record<string, unknown>> = []
  const quotes: Array<Record<string, unknown>> = []
  const policies: Array<Record<string, unknown>> = []
  const policyEvents: Array<Record<string, unknown>> = []

  await page.route('http://localhost:8000/api/v1/**', async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const method = request.method()
    const respond = (json: unknown, status = 200) => route.fulfill({ json, status, headers: CORS_HEADERS })

    if (method === 'OPTIONS') return route.fulfill({ status: 204, headers: CORS_HEADERS })
    if (path === '/api/v1/auth/profile' && method === 'POST') {
      hasProfile = true
      return respond(DEMO_MERCHANT, 201)
    }
    if (path === '/api/v1/merchants/me') {
      return hasProfile ? respond(DEMO_MERCHANT) : respond({ detail: 'Merchant profile not found.' }, 404)
    }
    if (path === '/api/v1/consents/me') {
      const types = ['payment_event_processing', 'restocking_detection', 'invoice_processing', 'insurance_offer_notifications']
      return respond(
        types.map(consent_type => ({
          consent_type,
          purpose: `Demo purpose for ${consent_type}`,
          status: grantedConsents.has(consent_type) ? 'granted' : 'not_granted',
          current_record: grantedConsents.has(consent_type)
            ? { id: `consent-${consent_type}`, consent_type, purpose: `Demo purpose for ${consent_type}`, status: 'granted', consent_text_version: 'v1', granted_at: '2026-12-16T00:00:00Z', revoked_at: null, created_at: '2026-12-16T00:00:00Z' }
            : null,
        })),
      )
    }
    if (path === '/api/v1/consents' && method === 'POST') {
      const body = request.postDataJSON() as { consent_type: string }
      grantedConsents.add(body.consent_type)
      const rec = { id: `consent-${body.consent_type}`, consent_type: body.consent_type, purpose: `Demo purpose for ${body.consent_type}`, status: 'granted', consent_text_version: 'v1', granted_at: '2026-12-16T00:00:00Z', revoked_at: null, created_at: '2026-12-16T00:00:00Z' }
      consentHistory.unshift(rec)
      return respond(rec, 201)
    }
    if (path === '/api/v1/consents/history') return respond(consentHistory)

    if (path === '/api/v1/events/simulate' && method === 'POST') {
      const event = {
        event_id: 'evt-demo-001',
        merchant_id: DEMO_MERCHANT.id,
        event_type: 'supplier_payment',
        amount: '25000.00',
        currency: 'INR',
        category: 'inventory_restock',
        merchant_reference: 'SIM-DEMO-001',
        event_time: '2026-12-16T08:00:00Z',
        source: 'SIMULATOR',
        created_at: '2026-12-16T08:00:00Z',
        latest_evaluation: null,
      }
      events.unshift(event)
      return respond(event, 201)
    }
    if (path === '/api/v1/events/evt-demo-001/evaluate' && method === 'POST') {
      const risk = {
        risk_event_id: 'risk-demo-001',
        payment_event_id: 'evt-demo-001',
        decision: 'POTENTIAL_RESTOCKING',
        eligible: true,
        reason_codes: ['DEMO_SUPPLIER_RESTOCK'],
        suppression_reason: null,
        rule_version: 'v1',
        evaluated_at: '2026-12-16T08:01:00Z',
      }
      risks.unshift(risk)
      if (events[0]) events[0].latest_evaluation = risk
      return respond(risk)
    }
    if (path === '/api/v1/events') return respond(events)
    if (path === '/api/v1/risk-events') return respond(risks)

    if (path === '/api/v1/invoices/upload' && method === 'POST') {
      const invoice = {
        invoice_id: 'inv-demo-001',
        merchant_id: DEMO_MERCHANT.id,
        original_filename: 'demo-invoice.pdf',
        mime_type: 'application/pdf',
        file_size: 128,
        status: 'UPLOADED',
        uploaded_at: '2026-12-16T08:02:00Z',
        processed_at: null,
        confirmed_at: null,
        updated_at: '2026-12-16T08:02:00Z',
        confirmed_data: null,
        extraction: null,
        extraction_history: [],
      }
      invoices.unshift(invoice)
      return respond({ invoice }, 201)
    }
    if (path === '/api/v1/invoices/inv-demo-001/process' && method === 'POST') {
      const inv = invoices[0]
      const doc = {
        header: { supplier_name: 'Demo Wholesale', supplier_gstin: null, invoice_number: 'DEMO-INV-1', invoice_date: '2026-12-16', merchant_name: 'Demo Kirana Mart [DEMO]', merchant_gstin: null, currency: 'INR', subtotal: '25000.00', taxable_amount: '25000.00', cgst: '0.00', sgst: '0.00', igst: '0.00', other_charges: '0.00', total_amount: '25000.00', purchase_category: 'inventory_restock' },
        items: [{ description: 'Stock lot', product_code_or_hsn: '1006', quantity: '10', unit: 'box', unit_price: '2500.00', taxable_amount: '25000.00', gst_rate: '0', gst_amount: '0.00', line_total: '25000.00', product_category: 'grocery' }],
      }
      const extraction = {
        extraction_id: 'ext-demo-001',
        extraction_version: 1,
        provider: 'MOCK_PROVIDER',
        model: 'demo-mock',
        extraction_status: 'COMPLETED',
        created_at: '2026-12-16T08:02:10Z',
        metadata: { warnings: [] },
        validation: { status: 'VALID', errors: [], warnings: [], differences: [] },
        raw_structured_output: doc,
        reviewed_output: doc,
      }
      inv.status = 'REVIEW_REQUIRED'
      inv.processed_at = '2026-12-16T08:02:10Z'
      inv.updated_at = '2026-12-16T08:02:10Z'
      inv.extraction = extraction
      inv.extraction_history = [extraction]
      return respond(inv)
    }
    if (path === '/api/v1/invoices/inv-demo-001/confirm' && method === 'POST') {
      const inv = invoices[0]
      inv.status = 'CONFIRMED'
      inv.confirmed_at = '2026-12-16T08:03:00Z'
      inv.updated_at = '2026-12-16T08:03:00Z'
      inv.confirmed_data = (inv.extraction as { reviewed_output: unknown }).reviewed_output
      return respond(inv)
    }
    if (path === '/api/v1/invoices/inv-demo-001') return respond(invoices[0])
    if (path === '/api/v1/invoices') return respond(invoices)

    if (path === '/api/v1/insurance/products') return respond([DEMO_PRODUCT])
    if (path === `/api/v1/insurance/products/${DEMO_PRODUCT.product_id}`) return respond(DEMO_PRODUCT)
    if (path === '/api/v1/insurance/signals') return respond(risks)
    if (path === '/api/v1/insurance/quotes/preview' && method === 'POST') {
      const quote = {
        quote_id: 'quote-demo-001',
        decision_id: 'decision-demo-001',
        status: 'PREVIEWED',
        demo_only: true,
        rule_version: 'elig-demo-v1',
        calculation_version: 'calc-demo-v1',
        dismissed_at: null,
        created_at: '2026-12-16T08:04:00Z',
        updated_at: '2026-12-16T08:04:00Z',
        expires_at: '2027-01-15T08:04:00Z',
        product: {
          name: DEMO_PRODUCT.name,
          version: DEMO_PRODUCT.version,
          product_version_id: DEMO_PRODUCT.product_version_id,
          coverage_description: DEMO_PRODUCT.coverage_description,
          covered_risks: DEMO_PRODUCT.covered_risks,
          exclusions: DEMO_PRODUCT.exclusions,
          deductible: DEMO_PRODUCT.deductible,
        },
        invoice: { invoice_id: 'inv-demo-001', invoice_version: 1 },
        eligibility: { status: 'ELIGIBLE', reasons: [] },
        premium: {
          currency: 'INR',
          eligible_sum_insured: '25000.00',
          base_rate_bps: 100,
          category_adjustment_bps: 0,
          effective_rate_bps: 100,
          base_premium_before_limits: '250.00',
          minimum_premium: '50.00',
          maximum_premium: '5000.00',
          limit_adjustment: null,
          base_premium: '250.00',
          tax_breakdown: [],
          final_indicative_premium: '250.00',
          calculation_version: 'calc-demo-v1',
          explanation: 'Illustrative demo calculation.',
        },
      }
      quotes.unshift(quote)
      return respond(quote, 201)
    }
    if (path === '/api/v1/insurance/quotes/quote-demo-001/save' && method === 'POST') {
      quotes[0].status = 'SAVED'
      return respond(quotes[0])
    }
    if (path === '/api/v1/insurance/quotes/quote-demo-001') return respond(quotes[0])
    if (path === '/api/v1/insurance/quotes') return respond(quotes)

    if (path === '/api/v1/simulations/policies' && method === 'POST') {
      policyEvents.push(
        { event_id: 'pe-1', sequence_number: 1, event_type: 'SIMULATION_REQUESTED', details: {}, demo_only: true, created_at: '2026-12-16T08:05:00Z' },
        { event_id: 'pe-2', sequence_number: 2, event_type: 'SIMULATED_POLICY_CREATED', details: {}, demo_only: true, created_at: '2026-12-16T08:05:01Z' },
        { event_id: 'pe-3', sequence_number: 3, event_type: 'SIMULATED_POLICY_ACTIVE', details: {}, demo_only: true, created_at: '2026-12-16T08:05:02Z' },
      )
      const policy = {
        policy_id: 'pol-demo-001',
        quote_id: 'quote-demo-001',
        simulated_reference_number: 'SIM-DEMO-2026-0001',
        policy_status: 'SIMULATED_POLICY_ACTIVE',
        simulation: true,
        is_real_policy: false,
        coverage_is_active: false,
        disclaimer_version: 'simulation-disclaimer-v1',
        product_snapshot: DEMO_PRODUCT,
        quote_snapshot: quotes[0],
        confirmed_at: '2026-12-16T08:05:00Z',
        created_at: '2026-12-16T08:05:00Z',
        updated_at: '2026-12-16T08:05:00Z',
        simulated_starts_at: '2026-12-16T08:05:00Z',
        simulated_expires_at: '2027-01-15T08:05:00Z',
        cancellation_reason: null,
        events: policyEvents,
      }
      policies.unshift(policy)
      return respond(policy, 201)
    }
    if (path === '/api/v1/simulations/policies/pol-demo-001/events') return respond({ events: policyEvents })
    if (path === '/api/v1/simulations/policies/pol-demo-001/cancel' && method === 'POST') {
      policies[0].policy_status = 'SIMULATED_POLICY_CANCELLED'
      policyEvents.push({ event_id: 'pe-4', sequence_number: 4, event_type: 'SIMULATED_POLICY_CANCELLED', details: { reason: 'Demo completed' }, demo_only: true, created_at: '2026-12-16T08:06:00Z' })
      return respond(policies[0])
    }
    if (path === '/api/v1/simulations/policies/pol-demo-001') return respond(policies[0])
    if (path === '/api/v1/simulations/policies') {
      return respond({ policy_status: 'SIMULATED_POLICY_HISTORY', simulation: true, is_real_policy: false, coverage_is_active: false, policies })
    }
    if (path === '/api/v1/ai/status') {
      return respond({
        mode: 'simulated',
        provider: 'MOCK_PROVIDER',
        model: 'simulated-demo-v1',
        available: true,
        status_label: 'SIMULATED_DEMO',
        reason: 'Explicit SIMULATED DEMO MODE active (not real AI).',
        is_simulated: true,
        last_success_at: null,
        last_error_at: null,
        last_error: null,
      })
    }
    if (path === '/api/v1/auth/me') {
      const auth = route.request().headers().authorization ?? ''
      const role = auth.includes(':consumer:') ? 'CONSUMER' : auth.includes(':admin:') ? 'ADMIN' : 'MERCHANT'
      return respond({
        user_id: '00000000-0000-4000-8000-000000000001',
        email: null,
        role,
        has_merchant_profile: false,
        has_consumer_profile: false,
      })
    }
    if (path === '/api/v1/ai/merchant-assistant' && method === 'POST') {
      return respond({
        answer: 'SIMULATED: Your confirmed invoice and restocking signal qualify for an indicative stock quote preview.',
        grounded_facts: ['Confirmed invoice DEMO-INV-1'],
        uncertainty_notes: ['SIMULATED demo response only'],
        suggested_next_steps: ['Review product exclusions before saving a quote preview.'],
        disclaimer: 'SIMULATED DEMO ONLY · NON-BINDING',
        ai_generated: true,
        is_simulated: true,
        provider: 'MOCK_PROVIDER',
        model: 'simulated-demo-v1',
      })
    }
    if (path === '/api/v1/consumer/catalogue') {
      return respond({
        scope_notice: 'PHASE 2 PLACEHOLDER · DEMO ONLY',
        illustrative_concepts: [{ id: '1', code: 'DEMO-STOCK-PROTECT', name: 'Demo Stock Protect', description: 'Illustrative merchant concept', availability: 'MVP Merchant Illustrative Concept' }],
      })
    }
    if (path === '/api/v1/consumer/history') {
      return respond({ demo_label: 'DEMO / SIMULATED / NO REAL COVERAGE', items: [{ id: '1', title: 'Protection Terminology Walkthrough', summary: 'Reviewed sum insured and exclusions.', status: 'SIMULATED_EXAMPLE' }] })
    }
    if (path === '/api/v1/consumer/me') {
      return respond({ detail: 'Consumer profile not found' }, 404)
    }
    if (path === '/api/v1/admin/overview') {
      return respond({
        metrics_note: 'Aggregated counts distinguish synthetic demo merchants from total platform records.',
        counts: { merchants: 1, synthetic_demo_merchants: 1, consumers: 0, invoices: 1, failed_invoices: 0, restocking_signals: 1, quotes: 1, simulated_policies: 1 },
        ai: { request_count: 2, success_count: 2, failure_count: 0, avg_latency_ms: 12.5, recent_errors: [] },
      })
    }
    if (path === '/api/v1/admin/ai-monitoring') {
      return respond({ provider: 'MOCK_PROVIDER', model: 'simulated-demo-v1', mode: 'simulated', available: true, status_label: 'SIMULATED_DEMO', reason: 'Simulated demo mode', last_success_at: null, last_error_at: null, last_error: null, telemetry: { request_count: 2, success_count: 2, failure_count: 0, avg_latency_ms: 12.5, recent_errors: [] } })
    }
    if (path === '/api/v1/admin/settings') {
      return respond({ app_name: 'suraksh(AI)', app_env: 'development', log_level: 'INFO', ai_mode: 'simulated', ai_provider: 'MOCK_PROVIDER', ai_available: true, invoice_storage_provider: 'local', dev_auth_enabled: true, api_rate_limit_per_minute: 120, auth_rate_limit_per_minute: 12, metrics_enabled: false, secrets_exposed: false })
    }

    return respond([])
  })

  // 0. Public landing page -> Sign In
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Protection that understands your business.' })).toBeVisible()
  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/suraksh-landing-desktop.png', fullPage: true })
  }
  await page.getByRole('button', { name: 'Sign In' }).first().click()
  await expect(page.getByRole('button', { name: 'Continue with local demo identity' })).toBeVisible()
  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/suraksh-login-desktop.png', fullPage: true })
  }

  // 1. Login & merchant profile
  await page.getByRole('button', { name: 'Continue with local demo identity' }).click()
  await page.getByLabel('Owner name').fill('Asha Rao')
  await page.getByLabel('Business name').fill('Demo Kirana Mart [DEMO]')
  await page.getByLabel('Phone').fill('9000000801')
  await page.getByRole('button', { name: 'Create merchant profile' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, Asha' })).toBeVisible()
  await expect(page.getByText('DEMO / SIMULATED / NON-BINDING', { exact: true }).first()).toBeVisible()

  // Grant all 4 consents
  await navigateTo(page, testInfo, 'Consent preferences')
  const grantButtons = page.getByRole('button', { name: 'Give consent' })
  while ((await grantButtons.count()) > 0) {
    await grantButtons.first().click()
  }

  // 2 & 3. Simulated supplier payment event + restocking evaluation
  await navigateTo(page, testInfo, 'Event simulator')
  await page.getByRole('button', { name: 'Generate synthetic event' }).click()
  await expect(page.getByRole('button', { name: 'Evaluate for restocking' })).toBeVisible()
  await page.getByRole('button', { name: 'Evaluate for restocking' }).click()
  await expect(page.getByText('Potential Restocking', { exact: true })).toBeVisible()

  // 4. Invoice upload, extraction, and confirmation
  await navigateTo(page, testInfo, 'Upload invoice')
  await page.getByLabel('Choose invoice').setInputFiles({
    name: 'demo-invoice.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4\n% demo\n'),
  })
  await page.getByRole('main').getByRole('button', { name: 'Upload invoice' }).click()
  await page.getByRole('button', { name: 'Process invoice' }).click()
  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/suraksh-invoice-ai-desktop.png', fullPage: true })
  }
  await page.getByRole('button', { name: 'Confirm invoice' }).click()
  await expect(page.getByText('CONFIRMED', { exact: true })).toBeVisible()

  // 5, 6, 7 & 8. Product discovery, quote preview, save, disclaimer confirmation, policy lifecycle & cancellation
  await navigateTo(page, testInfo, 'Product catalogue & quotes')
  await expect(page.getByText('Demo Stock Protect [ILLUSTRATIVE]')).toBeVisible()
  await page.getByRole('button', { name: 'View product details' }).first().click()
  await page.getByRole('button', { name: 'Check eligibility and preview quote' }).click()
  await page.getByLabel('Confirmed purchase invoice').selectOption('inv-demo-001')
  await page.getByRole('button', { name: 'Preview illustrative quote' }).click()
  await expect(page.getByText('ELIGIBLE', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Save preview' }).click()
  await page.getByRole('button', { name: 'Review simulation' }).click()
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'Continue simulation' }).click()
  await expect(page.getByText('SIMULATED_POLICY_ACTIVE', { exact: true }).first()).toBeVisible()
  await page.getByLabel('Reason for cancellation').fill('Demo walkthrough verified')
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: 'Cancel simulated record' }).click()
  await expect(page.getByText('SIMULATED_POLICY_CANCELLED', { exact: true }).first()).toBeVisible()

  // Return to Overview and verify 8 of 8 stages completed + Merchant AI Assistant + responsive layout
  await navigateTo(page, testInfo, 'Merchant AI Assistant')
  await page.getByRole('button', { name: /What types of insurance might suit my shop\?/i }).click()
  await expect(page.getByText(/Your confirmed invoice and restocking signal qualify/i)).toBeVisible()
  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/suraksh-merchant-assistant-desktop.png', fullPage: true })
  }

  await navigateTo(page, testInfo, 'Overview')
  await expect(page.getByText('8 of 8 stages completed for this merchant.')).toBeVisible()
  const dimensions = await page.evaluate(() => ({
    documentWidth: document.documentElement.scrollWidth,
    viewportWidth: document.documentElement.clientWidth,
  }))
  expect(dimensions.documentWidth).toBeLessThanOrEqual(dimensions.viewportWidth)

  if (testInfo.project.name === 'desktop') {
    await page.screenshot({ path: '../docs/screenshots/task008-demo-desktop.png', fullPage: true })
  } else if (testInfo.project.name === 'tablet') {
    await page.screenshot({ path: '../docs/screenshots/task008-demo-tablet.png', fullPage: true })
  } else {
    await page.screenshot({ path: '../docs/screenshots/task008-demo-mobile.png', fullPage: true })
    await page.getByRole('button', { name: 'Open navigation' }).click()
    await page.screenshot({ path: '../docs/screenshots/suraksh-mobile-nav.png', fullPage: true })
  }
})

test('consumer and admin portals enforce role access and render cleanly', async ({ page }, testInfo) => {
  if (testInfo.project.name !== 'desktop') return

  await page.route('http://localhost:8000/**', async route => {
    const url = new URL(route.request().url())
    const path = url.pathname
    const auth = route.request().headers().authorization ?? ''
    const respond = (body: unknown, status = 200) =>
      route.fulfill({ status, headers: { ...CORS_HEADERS, 'content-type': 'application/json' }, body: JSON.stringify(body) })
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers: CORS_HEADERS })
    if (path === '/api/v1/auth/me') {
      const role = auth.includes(':admin:') ? 'ADMIN' : 'CONSUMER'
      return respond({ user_id: '00000000-0000-4000-8000-000000000002', email: null, role, has_merchant_profile: false, has_consumer_profile: false })
    }
    if (path === '/api/v1/consumer/me') return respond({ detail: 'Consumer profile not found' }, 404)
    if (path === '/api/v1/consumer/catalogue') return respond({ scope_notice: 'PHASE 2 PLACEHOLDER · DEMO ONLY', illustrative_concepts: [] })
    if (path === '/api/v1/consumer/history') return respond({ demo_label: 'DEMO / SIMULATED / NO REAL COVERAGE', items: [] })
    if (path === '/api/v1/admin/overview') return respond({ metrics_note: 'Aggregated counts', counts: { merchants: 1, synthetic_demo_merchants: 1, consumers: 1, invoices: 1, failed_invoices: 0, restocking_signals: 1, quotes: 1, simulated_policies: 1 }, ai: { request_count: 1, success_count: 1, failure_count: 0, avg_latency_ms: 10, recent_errors: [] } })
    if (path === '/api/v1/admin/ai-monitoring') return respond({ provider: 'MOCK_PROVIDER', model: 'simulated-demo-v1', mode: 'simulated', available: true, status_label: 'SIMULATED_DEMO', reason: 'Simulated demo', last_success_at: null, last_error_at: null, last_error: null, telemetry: { request_count: 1, success_count: 1, failure_count: 0, avg_latency_ms: 10, recent_errors: [] } })
    if (path === '/api/v1/admin/settings') return respond({ app_name: 'suraksh(AI)', app_env: 'development', log_level: 'INFO', ai_mode: 'simulated', ai_provider: 'MOCK_PROVIDER', ai_available: true, invoice_storage_provider: 'local', dev_auth_enabled: true, api_rate_limit_per_minute: 120, auth_rate_limit_per_minute: 12, metrics_enabled: false, secrets_exposed: false })
    return respond([])
  })

  await page.goto('/login')
  await page.getByRole('button', { name: 'Local Consumer' }).click()
  await expect(page.getByRole('heading', { name: 'Consumer Protection Education' })).toBeVisible()
  await page.screenshot({ path: '../docs/screenshots/suraksh-consumer-desktop.png', fullPage: true })

  await page.getByRole('button', { name: 'Sign out' }).click()
  await page.goto('/login')
  await page.getByRole('button', { name: 'Local Admin' }).click()
  await expect(page.getByRole('heading', { name: 'Platform Health & Telemetry' })).toBeVisible()
  await page.screenshot({ path: '../docs/screenshots/suraksh-admin-desktop.png', fullPage: true })
})
