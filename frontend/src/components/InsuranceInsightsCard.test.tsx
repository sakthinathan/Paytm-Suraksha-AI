import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { InsuranceInsightsCard } from './InsuranceInsightsCard'
import { getInsuranceInsights } from '../services/api'

vi.mock('../services/api', () => ({
  getInsuranceInsights: vi.fn(),
  submitMerchantFeedback: vi.fn(async () => ({})),
}))

const mockGet = vi.mocked(getInsuranceInsights)

describe('InsuranceInsightsCard', () => {
  it('renders confirmed purchase summary, demo disclosure, recommendations and quote action', async () => {
    mockGet.mockResolvedValue({
      merchant_business_type: 'kirana',
      purchase_intelligence: {
        merchant_business_type: 'kirana',
        confirmed_invoice_count: 1,
        unconfirmed_invoice_count: 2,
        total_confirmed_purchase_spend: '21567.00',
        total_confirmed_tax: '1027.00',
        suppliers: ['Demo Wholesale Distributors'],
        detected_categories: ['cooking_oil', 'packaged_food'],
        latest_confirmed_at: '2026-12-18T12:00:00Z',
        data_basis: 'HISTORICAL_CONFIRMED_PURCHASES',
      },
      potential_risk_categories: ['Fire and electrical damage', 'Theft and burglary'],
      recommendations: [
        {
          category: 'STOCK_PROTECTION',
          title: 'Merchant Stock Protection',
          relevance_reason: 'Your confirmed purchase records include cooking oil and packaged food.',
          evidence: ['Confirmed purchase records: 1 invoice(s), INR 21567.00'],
          risks_addressed: ['Fire and electrical damage'],
          key_exclusions: ['Wear and tear'],
          missing_information: ['Current physical stock value'],
          catalogue_available: true,
          matching_product_code: 'MERCHANT_STOCK_PROTECTION',
          matching_product_id: 'prod-1',
          matching_product_name: 'Merchant Stock Protection [DEMO]',
          catalogue_version: 'v1.0',
          quote_available: true,
          data_freshness: '2026-12-18T12:00:00Z',
          data_basis: 'MERCHANT_CONFIRMED_PURCHASES',
          demo_only: true,
          disclosures: ['DEMO ONLY', 'SIMULATED', 'NON-BINDING', 'NO ACTIVE INSURANCE COVERAGE'],
        },
      ],
      catalogue_versions: ['MERCHANT_STOCK_PROTECTION:v1.0'],
      disclosures: ['DEMO ONLY', 'SIMULATED', 'NON-BINDING', 'NO ACTIVE INSURANCE COVERAGE'],
    })
    const onViewQuotes = vi.fn()
    render(<InsuranceInsightsCard token="tok" onViewQuotes={onViewQuotes} />)
    expect(await screen.findByText('Merchant Stock Protection')).toBeTruthy()
    expect(screen.getByText(/NO ACTIVE INSURANCE COVERAGE/)).toBeTruthy()
    expect(screen.getByText(/2 unconfirmed invoice\(s\) excluded/)).toBeTruthy()
    expect(screen.getByText(/Historical confirmed purchases do not prove current stock on hand/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'View illustrative quote' }))
    await waitFor(() => expect(onViewQuotes).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('button', { name: 'Useful' }))
    fireEvent.click(screen.getByRole('button', { name: 'Report irrelevant' }))
    expect(await screen.findByRole('status')).toBeTruthy()
  })
})
