import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { IntelligenceHub } from './IntelligenceHub'
import { getSurakshaIntelligence, runWhatIfScenario } from '../services/api'

vi.mock('../services/api', () => ({
  getSurakshaIntelligence: vi.fn(),
  runWhatIfScenario: vi.fn(),
}))

const mockIntel = vi.mocked(getSurakshaIntelligence)
const mockWhatIf = vi.mocked(runWhatIfScenario)

describe('IntelligenceHub', () => {
  it('renders explainable risk graph, updates selected evidence, and runs what-if scenario', async () => {
    mockIntel.mockResolvedValue({
      context: {
        engine_name: 'Suraksha Intelligence Engine',
        business_category: 'kirana',
        purchase_intelligence: {
          merchant_business_type: 'kirana',
          confirmed_invoice_count: 1,
          unconfirmed_invoice_count: 0,
          total_confirmed_purchase_spend: '21567.00',
          total_confirmed_tax: '1027.00',
          suppliers: ['Demo Wholesale Distributors'],
          detected_categories: ['packaged_food'],
          latest_confirmed_at: '2026-12-18T12:00:00Z',
          data_basis: 'HISTORICAL_CONFIRMED_PURCHASES',
        },
        payment_activity_signals: {
          event_count: 1,
          total_simulated_amount: '15000.00',
          latest_event_at: '2026-12-18T10:00:00Z',
          source: 'SIMULATOR',
          disclosure: 'Synthetic demo payment events only.',
        },
        restocking_signals: {
          signal_count: 1,
          latest_signal_at: '2026-12-18T10:00:00Z',
          note: 'Restocking signals do not prove current stock ownership.',
        },
        missing_information: ['Current physical stock valuation'],
      },
      risk_assessments: [
        {
          risk_category: 'fire_and_electrical',
          label: 'Fire & electrical damage',
          exposure_status: 'POTENTIAL_EXPOSURE',
          is_confirmed: false,
          supporting_evidence: ['Confirmed supplier purchases total INR 21567.00.'],
          evidence_source: 'confirmed_invoices',
          evidence_freshness: '2026-12-18T12:00:00Z',
          missing_information: ['Fire safety setup'],
          questions_for_merchant: ['Do you have fire extinguishers?'],
        },
      ],
      risk_graph: {
        nodes: [
          {
            id: 'n1',
            stage: 'EVIDENCE',
            title: 'Merchant Evidence',
            summary: '1 confirmed invoice',
            evidence: ['Demo Wholesale Distributors'],
          },
          {
            id: 'n2',
            stage: 'PRODUCT',
            title: 'Merchant Stock Protection [DEMO]',
            summary: 'Demo catalogue v1.0',
            evidence: ['Exclusions: Wear and tear'],
          },
        ],
        edges: [{ from_id: 'n1', to_id: 'n2', relation: 'matches_catalogue' }],
      },
      recommendations: [],
      disclosures: ['DEMO ONLY', 'SIMULATED', 'NON-BINDING', 'NO ACTIVE INSURANCE COVERAGE'],
    })

    mockWhatIf.mockResolvedValue({
      scenario_type: 'stock_damage',
      title: 'What if eligible stock is damaged?',
      supported: true,
      product_code: 'MERCHANT_STOCK_PROTECTION',
      product_name: 'Merchant Stock Protection [DEMO]',
      catalogue_version: 'v1.0',
      hypothetical_loss: '200000.00',
      coverage_limit: '300000.00',
      deductible: '1000.00',
      illustrative_payable: '199000.00',
      applicable_exclusions: ['Wear and tear'],
      assumptions: ['Illustrative calculation only.'],
      limitation_reason: 'Not a guaranteed claim payout.',
      disclosures: ['DEMO ONLY', 'SIMULATED', 'NON-BINDING', 'NOT A GUARANTEED CLAIM PAYOUT'],
    })

    render(<IntelligenceHub token="tok" onOpenQuotes={vi.fn()} />)
    expect(await screen.findByText('Explainable AI Risk Graph')).toBeTruthy()
    fireEvent.click(screen.getByText('Merchant Stock Protection [DEMO]'))
    expect(screen.getByText(/Exclusions: Wear and tear/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Simulate scenario' }))
    await waitFor(() => expect(screen.getByText(/Illustrative payable: ₹199000.00/)).toBeTruthy())
  })
})
