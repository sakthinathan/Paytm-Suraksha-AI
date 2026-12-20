import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { InvoiceDetail, InvoiceHistory, InvoiceUploader } from './InvoiceTools'
import type { Invoice, InvoiceData } from '../types/merchant'
import { confirmInvoice, deleteInvoice, getInvoices, processInvoice, rejectInvoice, reviewInvoice, uploadInvoice } from '../services/api'

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error { constructor(message: string, readonly status: number) { super(message) } },
  confirmInvoice: vi.fn(), deleteInvoice: vi.fn(), downloadInvoiceFile: vi.fn(), getAIStatus: vi.fn(async () => ({ mode: 'simulated', provider: 'MOCK_PROVIDER', model: 'simulated-demo-v1', available: true, status_label: 'SIMULATED_DEMO', reason: 'Simulated demo mode', is_simulated: true, last_success_at: null, last_error_at: null, last_error: null })), getInvoices: vi.fn(), processInvoice: vi.fn(), rejectInvoice: vi.fn(), reviewInvoice: vi.fn(), uploadInvoice: vi.fn(),
}))
const data: InvoiceData = {
  header: { supplier_name: null, supplier_gstin: null, invoice_number: null, invoice_date: null, merchant_name: null, merchant_gstin: null, currency: null, subtotal: null, taxable_amount: null, cgst: null, sgst: null, igst: null, other_charges: null, total_amount: null, purchase_category: null },
  items: [],
}
const base: Invoice = {
  invoice_id: 'invoice-1', merchant_id: 'merchant-1', original_filename: 'bill.pdf', content_type: 'application/pdf', file_size: 123, file_sha256: 'abc', status: 'REVIEW_REQUIRED', uploaded_at: '2026-01-01T00:00:00Z', processed_at: '2026-01-01T00:00:00Z', confirmed_at: null, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z', extraction_history: [], confirmed_data: null,
  extraction: { extraction_id: 'extract-1', extraction_version: 1, provider: 'MOCK_PROVIDER', model: 'empty-review-template-v1', raw_structured_output: data, reviewed_output: null, metadata: { provider: 'MOCK_PROVIDER', model: 'empty-review-template-v1', extraction_status: 'COMPLETED', overall_confidence: null, field_confidence: {}, warnings: ['Mock mode does not read document contents.'], extracted_at: '2026-01-01T00:00:00Z' }, validation: { status: 'REVIEW_REQUIRED', errors: [], warnings: ['INVOICE_DATE_MISSING_REVIEW_REQUIRED'], differences: [] }, created_at: '2026-01-01T00:00:00Z' },
}
const mocks = { confirmInvoice: vi.mocked(confirmInvoice), deleteInvoice: vi.mocked(deleteInvoice), getInvoices: vi.mocked(getInvoices), processInvoice: vi.mocked(processInvoice), rejectInvoice: vi.mocked(rejectInvoice), reviewInvoice: vi.mocked(reviewInvoice), uploadInvoice: vi.mocked(uploadInvoice) }

describe('invoice workflow UI', () => {
  beforeEach(() => vi.clearAllMocks())
  it('rejects unsupported files before upload', async () => {
    render(<InvoiceUploader token="token" onUploaded={vi.fn()} onManageConsent={vi.fn()}/>); const file = new File(['no'], 'invoice.txt', { type: 'text/plain' }); fireEvent.change(screen.getByLabelText('Choose invoice'), { target: { files: [file] } }); fireEvent.click(screen.getByRole('button', { name: 'Upload invoice' })); expect((await screen.findByRole('alert')).textContent).toContain('PDF, JPEG or PNG'); expect(mocks.uploadInvoice).not.toHaveBeenCalled()
  })
  it('rejects an oversized file immediately when selected', async () => {
    render(<InvoiceUploader token="token" onUploaded={vi.fn()} onManageConsent={vi.fn()}/>)
    const file = new File([new Uint8Array(10 * 1024 * 1024 + 1)], 'large.pdf', { type: 'application/pdf' })
    fireEvent.change(screen.getByLabelText('Choose invoice'), { target: { files: [file] } })
    expect((await screen.findByRole('alert')).textContent).toContain('10 MB')
    expect((screen.getByRole('button', { name: 'Upload invoice' }) as HTMLButtonElement).disabled).toBe(true)
    expect(mocks.uploadInvoice).not.toHaveBeenCalled()
  })
  it('submits a supported invoice and opens the returned record', async () => {
    mocks.uploadInvoice.mockResolvedValue({ invoice: base, duplicate: false }); const onUploaded = vi.fn(); render(<InvoiceUploader token="token" onUploaded={onUploaded} onManageConsent={vi.fn()}/>); const file = new File(['%PDF-1.4'], 'invoice.pdf', { type: 'application/pdf' }); fireEvent.change(screen.getByLabelText('Choose invoice'), { target: { files: [file] } }); fireEvent.click(screen.getByRole('button', { name: 'Upload invoice' })); await waitFor(() => expect(onUploaded).toHaveBeenCalledWith(base)); expect(mocks.uploadInvoice).toHaveBeenCalled()
  })
  it('shows extraction provider and lets a merchant correct and confirm values', async () => {
    const correctedData = { ...data, header: { ...data.header, supplier_name: 'Asha Wholesale' } }; const reviewed = { ...base, extraction: { ...base.extraction!, reviewed_output: correctedData } }; mocks.reviewInvoice.mockResolvedValue(reviewed); mocks.confirmInvoice.mockResolvedValue({ ...reviewed, status: 'CONFIRMED', confirmed_data: correctedData }); const onChange = vi.fn(); const { rerender } = render(<InvoiceDetail token="token" invoice={base} onChange={onChange} onManageConsent={vi.fn()}/>); expect(screen.getByText(/MOCK PROVIDER/)).toBeTruthy(); expect(screen.getByText(/Mock mode does not read/)).toBeTruthy(); expect(screen.getByText(/Invoice Date Missing Review Required/)).toBeTruthy(); fireEvent.change(screen.getByLabelText(/^Supplier name/), { target: { value: 'Asha Wholesale' } }); fireEvent.click(screen.getByRole('button', { name: 'Save merchant corrections' })); await waitFor(() => expect(mocks.reviewInvoice).toHaveBeenCalled()); expect(mocks.reviewInvoice.mock.calls[0][2].header.supplier_name).toBe('Asha Wholesale'); rerender(<InvoiceDetail token="token" invoice={reviewed} onChange={onChange} onManageConsent={vi.fn()}/>); fireEvent.click(screen.getByRole('button', { name: 'Confirm invoice' })); await waitFor(() => expect(mocks.confirmInvoice).toHaveBeenCalledWith('token', 'invoice-1'))
  })
  it('submits invoice rejection', async () => {
    mocks.rejectInvoice.mockResolvedValue({ ...base, status: 'REJECTED' }); render(<InvoiceDetail token="token" invoice={base} onChange={vi.fn()} onManageConsent={vi.fn()}/>); fireEvent.click(screen.getByRole('button', { name: 'Reject invoice' })); await waitFor(() => expect(mocks.rejectInvoice).toHaveBeenCalledWith('token', 'invoice-1', 'Merchant rejected after review'))
  })
  it('renders invoice history records and loading/error states', async () => {
    mocks.getInvoices.mockImplementation(() => new Promise(() => {})); const { rerender } = render(<InvoiceHistory token="first" onSelect={vi.fn()}/>); expect(screen.getByText('Loading invoice history…')).toBeTruthy(); mocks.getInvoices.mockResolvedValue([base]); rerender(<InvoiceHistory token="second" onSelect={vi.fn()}/>); expect(await screen.findByText('bill.pdf')).toBeTruthy(); mocks.getInvoices.mockRejectedValue(new Error('offline')); rerender(<InvoiceHistory token="third" onSelect={vi.fn()}/>); expect((await screen.findByRole('alert')).textContent).toContain('offline')
  })
  it('displays Gemini fallback badge, model, and attempts audit when fallback was used', () => {
    const geminiInvoice: Invoice = {
      ...base,
      extraction: {
        ...base.extraction!,
        provider: 'GEMINI',
        primary_provider: 'OPENAI_RESPONSES',
        fallback_used: true,
        model: 'gemini-3.8-flash',
        metadata: {
          ...base.extraction!.metadata,
          provider: 'GEMINI',
          primary_provider: 'OPENAI_RESPONSES',
          fallback_used: true,
          model: 'gemini-3.8-flash',
          warnings: [],
        },
      },
      extraction_attempts: [
        {
          id: 'att-2', invoice_id: 'invoice-1', extraction_id: 'extract-1', extraction_version: 1,
          provider: 'GEMINI', model: 'gemini-3.8-flash', attempt_number: 2, is_fallback: true,
          started_at: '2026-01-01T00:00:02Z', completed_at: '2026-01-01T00:00:03Z',
          status: 'SUCCESS', error_category: null, validation_status: 'PASSED', response_id: 'gem-1',
          consent_text_version: 'v2-multi-ai',
        },
        {
          id: 'att-1', invoice_id: 'invoice-1', extraction_id: 'extract-1', extraction_version: 1,
          provider: 'OPENAI_RESPONSES', model: 'gpt-4o-mini', attempt_number: 1, is_fallback: false,
          started_at: '2026-01-01T00:00:00Z', completed_at: '2026-01-01T00:00:01Z',
          status: 'FAILED', error_category: 'empty_output', validation_status: 'SKIPPED', response_id: null,
          consent_text_version: 'v2-multi-ai',
        },
      ],
    }
    render(<InvoiceDetail token="token" invoice={geminiInvoice} onChange={vi.fn()} onManageConsent={vi.fn()}/>)
    expect(screen.getByText(/GEMINI · gemini-3.8-flash/)).toBeTruthy()
    expect(screen.getByText(/Fallback used \(OPENAI_RESPONSES → GEMINI\)/)).toBeTruthy()
    expect(screen.getByTestId('latest-extraction-summary').textContent).toContain('VALIDATION PASSED')
    expect(screen.getByText(/Historical extraction attempts \(1\)/)).toBeTruthy()
    expect(screen.getByText(/OPENAI_RESPONSES \(gpt-4o-mini\) · FAILED/)).toBeTruthy()
  })
  it('shows currency correction message, disables confirm on error, and clears error after save', async () => {
    const invalidInvoice: Invoice = {
      ...base,
      extraction: {
        ...base.extraction!,
        validation: { status: 'INVALID', errors: ['CURRENCY_FORMAT_INVALID'], warnings: [], differences: [] },
      },
    }
    const fixedData: InvoiceData = { ...data, header: { ...data.header, currency: 'INR' } }
    const fixedInvoice: Invoice = {
      ...base,
      extraction: {
        ...base.extraction!,
        reviewed_output: fixedData,
        validation: { status: 'VALID', errors: [], warnings: [], differences: [] },
      },
    }
    mocks.reviewInvoice.mockResolvedValueOnce(fixedInvoice)
    const onChange = vi.fn()
    const { rerender } = render(<InvoiceDetail token="token" invoice={invalidInvoice} onChange={onChange} onManageConsent={vi.fn()}/>)
    expect(screen.getByText(/Currency format invalid — enter a 3-letter ISO 4217 code/)).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Confirm invoice' }) as HTMLButtonElement).disabled).toBe(true)

    fireEvent.change(screen.getByLabelText(/^Currency/), { target: { value: 'Rs.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save merchant corrections' }))
    await waitFor(() => expect(mocks.reviewInvoice).toHaveBeenCalled())
    expect(onChange).toHaveBeenCalledWith(fixedInvoice)

    rerender(<InvoiceDetail token="token" invoice={fixedInvoice} onChange={onChange} onManageConsent={vi.fn()}/>)
    expect(screen.queryByText(/Currency format invalid/)).toBeNull()
    expect((screen.getByRole('button', { name: 'Confirm invoice' }) as HTMLButtonElement).disabled).toBe(false)
  })
  it('renders FALLBACK FAILED and newest-first historical attempts cleanly', () => {
    const multiAttemptInvoice: Invoice = {
      ...base,
      extraction: {
        ...base.extraction!,
        extraction_version: 2,
        provider: 'OPENAI_RESPONSES',
        model: 'gpt-6.1-terra',
        metadata: { ...base.extraction!.metadata, provider: 'OPENAI_RESPONSES', model: 'gpt-6.1-terra', warnings: [] },
        validation: { status: 'VALID', errors: [], warnings: [], differences: [] },
      },
      extraction_attempts: [
        {
          id: 'att-3', invoice_id: 'invoice-1', extraction_id: 'extract-2', extraction_version: 2,
          provider: 'OPENAI_RESPONSES', model: 'gpt-6.1-terra', attempt_number: 1, is_fallback: false,
          started_at: '2026-01-02T00:00:00Z', completed_at: '2026-01-02T00:00:01Z',
          status: 'SUCCESS', error_category: null, validation_status: 'PASSED', response_id: 'resp-3',
          consent_text_version: 'v2-multi-ai',
        },
        {
          id: 'att-2', invoice_id: 'invoice-1', extraction_id: null, extraction_version: null,
          provider: 'GEMINI', model: 'gemini-2.5-flash', attempt_number: 2, is_fallback: true,
          started_at: '2026-01-01T00:00:02Z', completed_at: '2026-01-01T00:00:03Z',
          status: 'FAILED', error_category: 'provider_http_error', validation_status: 'SKIPPED', response_id: null,
          consent_text_version: 'v2-multi-ai',
        },
      ],
    }
    render(<InvoiceDetail token="token" invoice={multiAttemptInvoice} onChange={vi.fn()} onManageConsent={vi.fn()}/>)
    expect(screen.getByTestId('latest-extraction-summary').textContent).toContain('v2')
    expect(screen.getByTestId('latest-extraction-summary').textContent).toContain('VALIDATION PASSED')
    expect(screen.getByText(/FALLBACK FAILED/)).toBeTruthy()
    expect(screen.getByText(/Provider returned an HTTP error/)).toBeTruthy()
  })
  it('shows safe failure message and retry button when all providers fail', () => {
    const failedInvoice: Invoice = { ...base, status: 'FAILED', extraction: null }
    render(<InvoiceDetail token="token" invoice={failedInvoice} onChange={vi.fn()} onManageConsent={vi.fn()}/>)
    expect(screen.getByText('AI extraction could not be completed. Your original invoice is safely retained. You can retry or review manually.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Retry extraction' })).toBeTruthy()
  })
  it('blocks deletion when legal hold is active and deletes invoice & extracted data otherwise', async () => {
    const heldInvoice: Invoice = { ...base, legal_hold: true, legal_hold_reason: 'Audit hold', retention_category: 'legal_obligation' }
    const { rerender } = render(<InvoiceDetail token="token" invoice={heldInvoice} onChange={vi.fn()} onManageConsent={vi.fn()}/>)
    expect((screen.getByRole('button', { name: 'Protected by legal hold' }) as HTMLButtonElement).disabled).toBe(true)

    mocks.deleteInvoice.mockResolvedValueOnce({
      invoice_id: 'invoice-1',
      status: 'DELETED',
      deleted_at: '2026-01-02T00:00:00Z',
      storage_deleted: true,
      extractions_deleted: 1,
      items_deleted: 0,
      audit_logs_preserved: true,
      message: 'Private invoice file and extracted data deleted. Immutable audit logs are preserved without invoice contents.',
    })
    const onChange = vi.fn()
    rerender(<InvoiceDetail token="token" invoice={base} onChange={onChange} onManageConsent={vi.fn()}/>)
    fireEvent.click(screen.getByRole('button', { name: 'Delete invoice & data' }))
    await waitFor(() => expect(mocks.deleteInvoice).toHaveBeenCalledWith('token', 'invoice-1', 'Merchant requested deletion'))
    expect(onChange).toHaveBeenCalled()
  })
})
