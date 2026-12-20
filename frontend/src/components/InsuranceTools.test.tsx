import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { InsuranceWorkspace } from './InsuranceTools'
import type { InsuranceProduct, Invoice, QuotePreview } from '../types/merchant'
import { ApiError, dismissInsuranceQuote, evaluateInsuranceEligibility, getInsuranceProducts, getInsuranceQuotes, getInsuranceSignals, getInvoice, getInvoices, previewInsuranceQuote, saveInsuranceQuote } from '../services/api'

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error { constructor(message: string, readonly status: number) { super(message) } },
  dismissInsuranceQuote: vi.fn(), evaluateInsuranceEligibility: vi.fn(), getInsuranceProducts: vi.fn(), getInsuranceQuotes: vi.fn(), getInsuranceSignals: vi.fn(), getInvoice: vi.fn(), getInvoices: vi.fn(), previewInsuranceQuote: vi.fn(), saveInsuranceQuote: vi.fn(),
}))

const product: InsuranceProduct = {
  product_id: 'product-1', product_version_id: 'version-1', product_code: 'DEMO-STOCK', version: '1.0.0', name: 'Merchant Stock Protection — DEMO', description: 'Illustrative inventory protection concept.', category: 'stock_protection', demo_status: 'ILLUSTRATIVE', coverage_description: 'Demo coverage for eligible inventory.', covered_risks: ['Illustrative fire damage'], exclusions: ['Theft'], sum_insured_min: '1000.00', sum_insured_max: '500000.00', deductible: '1000.00', eligibility_configuration: { requires_restocking_signal: false }, premium_configuration: {}, effective_from: '2026-01-01T00:00:00Z', effective_until: null, active: true, is_current: true,
}
const invoice: Invoice = {
  invoice_id: 'invoice-1', merchant_id: 'merchant-1', original_filename: 'confirmed.pdf', content_type: 'application/pdf', file_size: 120, file_sha256: 'sha', status: 'CONFIRMED', uploaded_at: '2026-10-01T00:00:00Z', processed_at: '2026-10-01T00:00:00Z', confirmed_at: '2026-10-01T00:00:00Z', created_at: '2026-10-01T00:00:00Z', updated_at: '2026-10-01T00:00:00Z', extraction: null, extraction_history: [], confirmed_data: { header: { supplier_name: 'Supplier', supplier_gstin: null, invoice_number: 'INV-1', invoice_date: '2026-10-01', merchant_name: 'Merchant', merchant_gstin: null, currency: 'INR', subtotal: '10000', taxable_amount: '10000', cgst: null, sgst: null, igst: null, other_charges: null, total_amount: '11800', purchase_category: 'inventory_restock' }, items: [] },
}
const quote: QuotePreview = {
  quote_id: 'quote-1', decision_id: 'decision-1', product: { name: product.name, covered_risks: ['Illustrative fire damage'], exclusions: ['Theft'], deductible: '1000.00' }, invoice: { invoice_id: 'invoice-1', invoice_version: 1 }, eligibility: { status: 'ELIGIBLE', reasons: [] }, premium: { currency: 'INR', eligible_sum_insured: '10000.00', base_rate_bps: 85, category_adjustment_bps: 0, effective_rate_bps: 85, base_premium_before_limits: '85.00', minimum_premium: '50.00', maximum_premium: '15000.00', limit_adjustment: null, base_premium: '85.00', tax_breakdown: [], final_indicative_premium: '85.00', calculation_version: 'indicative-v1', explanation: 'Illustrative calculation.' }, rule_version: 'eligibility-v1', calculation_version: 'indicative-v1', status: 'PREVIEWED', expires_at: '2026-12-23T00:00:00Z', dismissed_at: null, created_at: '2026-12-16T00:00:00Z', updated_at: '2026-12-16T00:00:00Z',
}

const mocks = { dismiss: vi.mocked(dismissInsuranceQuote), evaluate: vi.mocked(evaluateInsuranceEligibility), products: vi.mocked(getInsuranceProducts), quotes: vi.mocked(getInsuranceQuotes), signals: vi.mocked(getInsuranceSignals), invoice: vi.mocked(getInvoice), invoices: vi.mocked(getInvoices), preview: vi.mocked(previewInsuranceQuote), save: vi.mocked(saveInsuranceQuote) }

describe('insurance discovery demo', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.products.mockResolvedValue([product]); mocks.quotes.mockResolvedValue([]); mocks.invoices.mockResolvedValue([invoice]); mocks.invoice.mockResolvedValue(invoice); mocks.signals.mockResolvedValue([])
  })

  it('shows the catalogue details, illustrative coverage and exclusions', async () => {
    render(<InsuranceWorkspace token="token" onManageConsent={vi.fn()}/>); expect(await screen.findByText('Merchant Stock Protection — DEMO')).toBeTruthy(); fireEvent.click(screen.getByRole('button', { name: 'View product details' })); expect(screen.getByText('DEMO PRODUCT · VERSION 1.0.0')).toBeTruthy(); expect(screen.getByText('Theft')).toBeTruthy(); expect(screen.getByText(/No insurer has approved them/)).toBeTruthy()
  })

  it('previews a confirmed invoice with a deterministic premium and saves the preview', async () => {
    mocks.preview.mockResolvedValue(quote); mocks.save.mockResolvedValue({ ...quote, status: 'SAVED' }); const onManageConsent = vi.fn(); render(<InsuranceWorkspace token="token" onManageConsent={onManageConsent}/>); await screen.findByText('Merchant Stock Protection — DEMO'); fireEvent.click(screen.getByRole('button', { name: 'View product details' })); fireEvent.click(screen.getByRole('button', { name: 'Check eligibility and preview quote' })); fireEvent.change(await screen.findByLabelText('Confirmed purchase invoice'), { target: { value: 'invoice-1' } }); await waitFor(() => expect(mocks.invoice).toHaveBeenCalledWith('token', 'invoice-1')); fireEvent.click(screen.getByRole('button', { name: 'Preview illustrative quote' })); expect(await screen.findByText('ELIGIBLE')).toBeTruthy(); expect(screen.getAllByText('₹85.00')).toHaveLength(3); expect(screen.getByText(/not a binding insurance offer/i)).toBeTruthy(); fireEvent.click(screen.getByRole('button', { name: 'Save preview' })); await waitFor(() => expect(mocks.save).toHaveBeenCalledWith('token', 'quote-1')); expect(screen.getByText('SAVED')).toBeTruthy()
  })

  it('shows empty and service error states for catalogue and quote history', async () => {
    mocks.products.mockResolvedValueOnce([]); const { rerender } = render(<InsuranceWorkspace token="first" onManageConsent={vi.fn()}/>); expect(await screen.findByText('No active demo products are available.')).toBeTruthy(); mocks.products.mockRejectedValueOnce(new Error('catalogue offline')); rerender(<InsuranceWorkspace token="second" onManageConsent={vi.fn()}/>); expect(await screen.findByRole('alert')).toBeTruthy(); fireEvent.click(screen.getByRole('tab', { name: 'Quote preview history' })); mocks.quotes.mockResolvedValueOnce([]); expect(await screen.findByText('No quote previews saved yet.')).toBeTruthy()
  })

  it('shows consent remediation on denied requests', async () => {
    mocks.products.mockRejectedValueOnce(new ApiError('Active consent is required', 403)); const onManageConsent = vi.fn(); render(<InsuranceWorkspace token="token" onManageConsent={onManageConsent}/>); const manage = await screen.findByRole('button', { name: /Manage consent preferences/ }); fireEvent.click(manage); expect(onManageConsent).toHaveBeenCalled()
  })

  it('excludes UPLOADED and REVIEW_REQUIRED invoices and refreshes to show newly confirmed invoices', async () => {
    const uploadedInvoice: Invoice = { ...invoice, invoice_id: 'inv-uploaded', original_filename: 'uploaded.pdf', status: 'UPLOADED', confirmed_at: null, confirmed_data: null }
    const reviewInvoice: Invoice = { ...invoice, invoice_id: 'inv-review', original_filename: 'review.pdf', status: 'REVIEW_REQUIRED', confirmed_at: null, confirmed_data: null }
    mocks.invoices.mockResolvedValueOnce([uploadedInvoice, reviewInvoice])
    render(<InsuranceWorkspace token="token" onManageConsent={vi.fn()}/>)
    await screen.findByText('Merchant Stock Protection — DEMO')
    fireEvent.click(screen.getByRole('button', { name: 'View product details' }))
    fireEvent.click(screen.getByRole('button', { name: 'Check eligibility and preview quote' }))
    expect(await screen.findByText('No confirmed invoices available. Please review and confirm an invoice first.')).toBeTruthy()
    expect(screen.queryByText(/uploaded\.pdf/)).toBeNull()
    expect(screen.queryByText(/review\.pdf/)).toBeNull()

    mocks.invoices.mockResolvedValueOnce([uploadedInvoice, reviewInvoice, invoice])
    fireEvent.click(screen.getByRole('button', { name: 'Refresh invoices & signals' }))
    expect(await screen.findByRole('option', { name: /confirmed\.pdf/ })).toBeTruthy()
  })

  it('requires a qualifying restocking signal, evaluates eligibility, and blocks invalid sum insured', async () => {
    const signalProduct: InsuranceProduct = { ...product, product_id: 'product-transit', product_code: 'DEMO-TRANSIT', name: 'Goods in Transit — DEMO', eligibility_configuration: { requires_restocking_signal: true } }
    mocks.products.mockResolvedValueOnce([signalProduct])
    mocks.signals.mockResolvedValueOnce([])
    render(<InsuranceWorkspace token="token" onManageConsent={vi.fn()}/>)
    await screen.findByText('Goods in Transit — DEMO')
    fireEvent.click(screen.getByRole('button', { name: 'View product details' }))
    fireEvent.click(screen.getByRole('button', { name: 'Check eligibility and preview quote' }))
    expect(await screen.findByText(/No qualifying restocking signal available/)).toBeTruthy()

    const signal = { risk_event_id: 'risk-1', payment_event_id: 'pay-1', amount: '12500.00', currency: 'INR', category: 'inventory_restock', event_time: '2026-10-01T00:00:00Z', evaluated_at: '2026-10-01T00:00:00Z' }
    mocks.signals.mockResolvedValueOnce([signal])
    fireEvent.click(screen.getByRole('button', { name: 'Refresh invoices & signals' }))
    const signalOption = await screen.findByRole('option', { name: /₹12,500\.00/ })
    expect(signalOption).toBeTruthy()

    fireEvent.change(screen.getByLabelText('Confirmed purchase invoice'), { target: { value: 'invoice-1' } })
    await waitFor(() => expect(mocks.invoice).toHaveBeenCalledWith('token', 'invoice-1'))
    fireEvent.change(screen.getByLabelText('Requested sum insured (INR)'), { target: { value: '100' } })
    fireEvent.click(screen.getByRole('button', { name: 'Preview illustrative quote' }))
    expect(await screen.findByText(/Requested sum insured must be between/)).toBeTruthy()
    expect(mocks.preview).not.toHaveBeenCalled()

    fireEvent.change(screen.getByLabelText('Requested sum insured (INR)'), { target: { value: '10000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Evaluate eligibility' }))
    expect(await screen.findByText('Select a qualifying restocking signal before continuing.')).toBeTruthy()
    expect(mocks.evaluate).not.toHaveBeenCalled()

    fireEvent.change(screen.getByLabelText('Qualifying restocking signal'), { target: { value: 'risk-1' } })
    mocks.evaluate.mockResolvedValueOnce({
      decision_id: 'decision-1',
      product_id: 'product-transit',
      product_version: '1.0.0',
      invoice_id: 'invoice-1',
      invoice_version: 1,
      risk_event_id: 'risk-1',
      status: 'ELIGIBLE',
      reasons: [],
      rule_version: 'eligibility-v1',
      calculation_version: 'indicative-v1',
      sum_insured: '10000.00',
      premium: null,
      created_at: '2026-10-01T00:00:00Z',
    })
    fireEvent.click(screen.getByRole('button', { name: 'Evaluate eligibility' }))
    await waitFor(() => expect(mocks.evaluate).toHaveBeenCalledWith('token', {
      invoice_id: 'invoice-1',
      product_id: 'product-transit',
      sum_insured: '10000',
      risk_event_id: 'risk-1',
    }))
    expect(await screen.findByText(/All configured demo rules passed/)).toBeTruthy()
  })
})
