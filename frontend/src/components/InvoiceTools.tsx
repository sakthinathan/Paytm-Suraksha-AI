import { useEffect, useState } from 'react'
import { ApiError, confirmInvoice, deleteInvoice, downloadInvoiceFile, getInvoices, processInvoice, rejectInvoice, reviewInvoice, uploadInvoice } from '../services/api'
import type { Invoice, InvoiceData, InvoiceHeader, InvoiceLine } from '../types/merchant'
import { AIStatusCard } from './AIStatusCard'
import { FileUpload } from './ui'

const MAX_FILE_BYTES = 10 * 1024 * 1024
const headerFields: { key: keyof InvoiceHeader; label: string; type?: string }[] = [
  { key: 'supplier_name', label: 'Supplier name' }, { key: 'supplier_gstin', label: 'Supplier GSTIN' },
  { key: 'invoice_number', label: 'Invoice number' }, { key: 'invoice_date', label: 'Invoice date', type: 'date' },
  { key: 'merchant_name', label: 'Buyer / merchant name' }, { key: 'merchant_gstin', label: 'Buyer GSTIN' },
  { key: 'currency', label: 'Currency' }, { key: 'purchase_category', label: 'Purchase category' },
  { key: 'subtotal', label: 'Subtotal', type: 'number' }, { key: 'taxable_amount', label: 'Taxable amount', type: 'number' },
  { key: 'cgst', label: 'CGST', type: 'number' }, { key: 'sgst', label: 'SGST', type: 'number' },
  { key: 'igst', label: 'IGST', type: 'number' }, { key: 'other_charges', label: 'Other charges', type: 'number' },
  { key: 'total_amount', label: 'Invoice total', type: 'number' },
]
const lineFields: { key: keyof InvoiceLine; label: string; type?: string }[] = [
  { key: 'description', label: 'Description' }, { key: 'product_code_or_hsn', label: 'HSN / product code' },
  { key: 'quantity', label: 'Quantity', type: 'number' }, { key: 'unit', label: 'Unit' },
  { key: 'unit_price', label: 'Unit price', type: 'number' }, { key: 'taxable_amount', label: 'Taxable', type: 'number' },
  { key: 'gst_rate', label: 'GST %', type: 'number' }, { key: 'gst_amount', label: 'GST amount', type: 'number' },
  { key: 'line_total', label: 'Line total', type: 'number' }, { key: 'product_category', label: 'Product category' },
]

export function InvoiceUploader({ token, onUploaded, onManageConsent }: { token: string; onUploaded: (invoice: Invoice) => void; onManageConsent: () => void }) {
  const [file, setFile] = useState<File | null>(null); const [progress, setProgress] = useState(0); const [busy, setBusy] = useState(false); const [error, setError] = useState('')
  function selectFile(selected: File | null) {
    setError('')
    if (!selected) { setFile(null); return }
    const name = selected.name.toLowerCase()
    if (!(name.endsWith('.pdf') || name.endsWith('.jpg') || name.endsWith('.jpeg') || name.endsWith('.png'))) { setFile(null); setError('Use a PDF, JPEG or PNG file.'); return }
    if (selected.size <= 0) { setFile(null); setError('The selected file is empty.'); return }
    if (selected.size > MAX_FILE_BYTES) { setFile(null); setError('Maximum invoice size is 10 MB.'); return }
    setFile(selected)
  }
  async function submit() {
    setError('')
    if (!file) { setError('Choose a PDF, JPEG or PNG invoice.'); return }
    setBusy(true); setProgress(0)
    try { const result = await uploadInvoice(token, file, setProgress); onUploaded(result.invoice) }
    catch (reason) { if (reason instanceof ApiError && reason.status === 403) setError('Invoice processing consent is required before uploading.'); else setError(reason instanceof Error ? reason.message : 'Could not upload the invoice.') }
    finally { setBusy(false) }
  }
  return <section className="invoice-card upload-card"><span className="invoice-demo-label">PRIVATE INVOICE · DEMO PROTOTYPE</span><h2>Upload a purchase invoice</h2><AIStatusCard token={token} compact/><p>Accepted files: PDF, JPEG or PNG. Maximum size 10 MB. PDF files may contain up to 10 pages.</p><FileUpload file={file} accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png" onFileChange={selectFile}/>{file && !busy && <button type="button" className="text-button invoice-remove-file" onClick={() => selectFile(null)}>Remove selected file</button>}{busy && <div className="upload-progress" role="progressbar" aria-label="Invoice upload progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}><span style={{ width: `${progress}%` }}/><small>{progress ? `Uploading ${progress}%` : 'Uploading invoice…'}</small></div>}{error && <div className="invoice-alert" role="alert">{error}{error.includes('consent') && <button className="text-button grant-button" onClick={onManageConsent}>Review consent →</button>}</div>}<button className="primary-button" disabled={busy || !file} onClick={() => void submit()}>{busy ? 'Uploading…' : 'Upload invoice'}</button><p className="invoice-private-note">Stored privately with authenticated access only (no public URLs). Never used for AI model training; governed by configurable retention and deletion controls.</p></section>
}

export function InvoiceHistory({ token, onSelect }: { token: string; onSelect: (invoice: Invoice) => void }) {
  const [invoices, setInvoices] = useState<Invoice[]>([]); const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  const [refreshTick, setRefreshTick] = useState(0)
  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    getInvoices(token)
      .then(value => { if (alive) setInvoices(value) })
      .catch(reason => { if (alive) setError(reason.message) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [token, refreshTick])
  if (loading) return <p className="muted-state">Loading invoice history…</p>
  if (error) return <div role="alert" className="invoice-alert">{error}</div>
  if (!invoices.length) return <p className="muted-state">No invoices uploaded yet.</p>
  return <div className="invoice-history-list"><div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 8 }}><button type="button" className="outline-button" onClick={() => setRefreshTick(t => t + 1)}>Refresh</button></div>{invoices.map(invoice => <button className="invoice-history-row" key={invoice.invoice_id} onClick={() => onSelect(invoice)}><span><b>{invoice.original_filename}</b><small>{new Date(invoice.uploaded_at).toLocaleString()} · {invoice.content_type}</small></span><span className={`invoice-status ${invoice.status.toLowerCase()}`}>{invoice.status.replace(/_/g, ' ')}</span></button>)}</div>
}

export function InvoiceDetail({ token, invoice, onChange, onManageConsent }: { token: string; invoice: Invoice; onChange: (invoice: Invoice) => void; onManageConsent: () => void }) {
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [progressMessage, setProgressMessage] = useState('')
  const extraction = invoice.extraction
  const extractedData = invoice.confirmed_data ?? extraction?.reviewed_output ?? extraction?.raw_structured_output
  async function action(kind: 'process' | 'confirm' | 'reject' | 'save') {
    setBusy(true); setError(''); setProgressMessage(kind === 'process' ? 'Processing invoice…' : '')
    try {
      let updated: Invoice
      if (kind === 'process') updated = await processInvoice(token, invoice.invoice_id)
      else if (kind === 'confirm') {
        updated = await confirmInvoice(token, invoice.invoice_id)
        setProgressMessage('Invoice confirmed (CONFIRMED). It is now available in Product catalogue & quotes.')
      } else if (kind === 'reject') {
        updated = await rejectInvoice(token, invoice.invoice_id, 'Merchant rejected after review')
        setProgressMessage('Invoice rejected.')
      } else if (editorData) {
        updated = await reviewInvoice(token, invoice.invoice_id, editorData)
        setProgressMessage("Merchant corrections saved. Click 'Confirm invoice' to finalize confirmation.")
      } else return
      onChange(updated)
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 403) setError('Invoice processing consent is required to access or change invoice contents.')
      else setError(reason instanceof Error ? reason.message : 'Invoice action failed.')
      setProgressMessage('')
    } finally { setBusy(false) }
  }
  const [editorData, setEditorData] = useState<InvoiceData | null>(null)
  useEffect(() => {
    setEditorData(invoice.extraction?.reviewed_output ?? invoice.extraction?.raw_structured_output ?? null)
  }, [invoice.extraction?.extraction_id, invoice.extraction?.extraction_version, invoice.updated_at])
  const attempts = [...(invoice.extraction_attempts ?? [])].sort((a, b) => {
    const timeDiff = new Date(b.started_at).getTime() - new Date(a.started_at).getTime()
    return timeDiff !== 0 ? timeDiff : b.attempt_number - a.attempt_number
  })
  const latestVersionAttempts = extraction
    ? attempts.filter(a => a.extraction_version === extraction.extraction_version)
    : []
  const latestAttempt = latestVersionAttempts[0] ?? attempts[0] ?? null
  const historicalAttempts = latestAttempt ? attempts.filter(a => a.id !== latestAttempt.id) : attempts
  const validationPassed = extraction ? extraction.validation.errors.length === 0 : false
  async function download() {
    try { const blob = await downloadInvoiceFile(token, invoice.invoice_id); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = invoice.original_filename; a.click(); URL.revokeObjectURL(url) }
    catch (reason) { if (reason instanceof ApiError && reason.status === 403) setError('Invoice processing consent is required to access the file.'); else setError(reason instanceof Error ? reason.message : 'Could not download the private invoice.') }
  }
  async function removeInvoice() {
    setBusy(true); setError(''); setProgressMessage('')
    try {
      const deleted = await deleteInvoice(token, invoice.invoice_id, 'Merchant requested deletion')
      setProgressMessage(deleted.message)
      onChange({ ...invoice, status: 'DELETED', original_filename: '[DELETED]', deleted_at: deleted.deleted_at, extraction: null, confirmed_data: null })
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not delete the invoice.')
    } finally { setBusy(false) }
  }
  return <div className="invoice-detail-stack"><section className="invoice-card invoice-summary"><div><span className="invoice-demo-label">PRIVATE INVOICE</span><h2>{invoice.original_filename}</h2><p>{invoice.content_type} · {(invoice.file_size / 1024 / 1024).toFixed(2)} MB · Uploaded {new Date(invoice.uploaded_at).toLocaleString()}</p>{invoice.retention_category && <small className="invoice-private-note">Retention: {invoice.retention_category}{invoice.retention_review_at ? ` · Review ${new Date(invoice.retention_review_at).toLocaleDateString()}` : ''}{invoice.legal_hold ? ` · LEGAL HOLD (${invoice.legal_hold_reason ?? 'Active'})` : ''}</small>}</div><span className={`invoice-status ${invoice.status.toLowerCase()}`}>{invoice.status.replace(/_/g, ' ')}</span><div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}><button className="outline-button" disabled={invoice.status === 'DELETED'} onClick={() => void download()}>Download original</button><button className="text-button revoke-button" disabled={busy || invoice.status === 'DELETED' || invoice.status === 'PROCESSING' || Boolean(invoice.legal_hold)} onClick={() => void removeInvoice()}>{invoice.legal_hold ? 'Protected by legal hold' : 'Delete invoice & data'}</button></div></section>
    {progressMessage && <p role="status" className="muted-state">{progressMessage}</p>}{error && <div role="alert" className="invoice-alert">{error}{error.includes('consent') && <button className="text-button grant-button" onClick={onManageConsent}>Review consent →</button>}</div>}
    {['UPLOADED', 'FAILED'].includes(invoice.status) && <section className="invoice-card"><h3>{invoice.status === 'FAILED' ? 'Extraction failed' : 'Ready to process'}</h3><p>{invoice.status === 'FAILED' ? 'AI extraction could not be completed. Your original invoice is safely retained. You can retry or review manually.' : 'Start schema-guided extraction using the configured provider.'}</p><button className="primary-button" disabled={busy} onClick={() => void action('process')}>{busy ? 'Processing…' : invoice.status === 'FAILED' ? 'Retry extraction' : 'Process invoice'}</button></section>}
    {invoice.status === 'PROCESSING' && <p role="status" className="muted-state">Invoice processing is in progress…</p>}
    {extraction && <section className="invoice-card extraction-card"><div className="extraction-heading"><div><span className="eyebrow">LATEST EXTRACTION · VERSION {extraction.extraction_version}</span><h2>Review extracted values</h2></div><div className="extraction-badges"><div className={`provider-badge ${extraction.provider.toLowerCase().includes('mock') ? 'mock' : 'real'}`}>{extraction.provider.includes('MOCK') ? 'MOCK PROVIDER' : extraction.provider.includes('GEMINI') ? 'GEMINI' : 'OPENAI'} · {extraction.model}</div>{extraction.fallback_used && <span className="provider-badge fallback">Fallback used ({extraction.primary_provider ?? 'OPENAI'} → {extraction.provider})</span>}</div></div>
      <div className="invoice-source-note" data-testid="latest-extraction-summary">
        <strong>Latest extraction summary:</strong>{' '}
        Provider: <b>{extraction.provider}</b> ({extraction.model}) · Version: <b>v{extraction.extraction_version}</b> · Provider status: <b>{extraction.metadata.extraction_status === 'COMPLETED' ? 'SUCCESS' : extraction.metadata.extraction_status}</b> · Validation: <b>{validationPassed ? 'VALIDATION PASSED' : 'VALIDATION FAILED'}</b> · Fallback: <b>{extraction.fallback_used ? `Yes (${extraction.primary_provider ?? 'OPENAI'} → ${extraction.provider})` : 'No'}</b>{latestAttempt?.consent_text_version ? <> · Consent: <b>{latestAttempt.consent_text_version}</b></> : null}
      </div>
      <div className="invoice-source-note">{extraction.reviewed_output ? 'Showing merchant-reviewed data and its current validation. Click Confirm invoice once all required fields pass validation.' : 'Extraction completed · Merchant review required. AI extracted values are suggestions and are not confirmed until you save and confirm this invoice.'}</div>
      {extraction.metadata.warnings.filter(w => !extraction.validation.warnings.includes(w)).map(w => <p className="invoice-warning" key={w}>{w}</p>)}
      {extractedData && <><h3>Invoice header</h3><div className="invoice-header-grid">{headerFields.map(field => <label key={field.key}>{field.label}<input type={field.type ?? 'text'} step={field.type === 'number' ? 'any' : undefined} disabled={invoice.status !== 'REVIEW_REQUIRED' || invoice.confirmed_at !== null} value={editorData?.header[field.key] ?? ''} onChange={e => setEditorData(current => current ? { ...current, header: { ...current.header, [field.key]: e.target.value || null } } : current)}/><small className="invoice-field-origin">{originLabel(editorData?.header[field.key], extraction.raw_structured_output.header[field.key], invoice.status)}</small></label>)}</div><div className="invoice-items-title"><h3>Line items</h3>{invoice.status === 'REVIEW_REQUIRED' && <button className="outline-button" onClick={() => setEditorData(current => current ? { ...current, items: [...current.items, emptyLine()] } : current)}>Add item</button>}</div><div className="invoice-line-list">{(editorData?.items ?? []).map((item, index) => <div className="invoice-line-card" key={index}><div className="invoice-line-heading"><b>Item {index + 1}</b><span>AI confidence: {item.confidence ?? 'Not provided'}</span>{invoice.status === 'REVIEW_REQUIRED' && <button aria-label={`Remove item ${index + 1}`} className="text-button revoke-button" onClick={() => setEditorData(current => current ? { ...current, items: current.items.filter((_, i) => i !== index) } : current)}>Remove</button>}</div><div className="invoice-line-grid">{lineFields.map(field => <label key={field.key}>{field.label}<input type={field.type ?? 'text'} step={field.type === 'number' ? 'any' : undefined} disabled={invoice.status !== 'REVIEW_REQUIRED'} value={item[field.key] ?? ''} onChange={e => setEditorData(current => current ? { ...current, items: current.items.map((line, i) => i === index ? { ...line, [field.key]: e.target.value || null } : line) } : current)}/><small className="invoice-field-origin">{originLabel(item[field.key], extraction.raw_structured_output.items[index]?.[field.key], invoice.status)}</small></label>)}</div></div>)}</div>
      {extraction.validation.errors.length > 0 && <div className="invoice-validation-error" role="alert"><b>Correction required before confirmation ({extraction.reviewed_output ? 'reviewed data' : 'extracted data'}):</b></div>}
      {extraction.validation.errors.map(value => <div className="invoice-validation-error" key={value}>{formatValidationError(value)}</div>)}{extraction.validation.warnings.map(value => <div className="invoice-warning" key={value}>{formatCode(value)}</div>)}{extraction.validation.differences.length > 0 && <div className="invoice-diff-panel"><b>Reconciliation differences · review required</b>{extraction.validation.differences.map(diff => <p key={diff.field}>{formatCode(diff.field)}: extracted {diff.extracted_value ?? 'missing'}, calculated {diff.calculated_value}, difference {diff.difference}</p>)}</div>}{historicalAttempts.length > 0 && <details className="invoice-version-history"><summary>Historical extraction attempts ({historicalAttempts.length})</summary>{historicalAttempts.map(attempt => <div key={attempt.id}><b>Attempt {attempt.attempt_number}{attempt.extraction_version ? ` (v${attempt.extraction_version})` : ''} · {attempt.provider} ({attempt.model}) · {attemptStatusLabel(attempt)}</b><p>Validation: {attemptValidationLabel(attempt.validation_status)}{attempt.is_fallback ? ' · Fallback attempt' : ''}{attempt.consent_text_version ? ` · Consent: ${attempt.consent_text_version}` : ''}{attempt.error_category ? ` · ${explainAttemptError(attempt.error_category)}` : ''}</p></div>)}</details>}{invoice.extraction_history.length > 1 && <details className="invoice-version-history"><summary>Earlier extraction versions ({invoice.extraction_history.length - 1})</summary>{invoice.extraction_history.slice(1).map(version => <div key={version.extraction_id}><b>Version {version.extraction_version} · {version.provider} · {new Date(version.created_at).toLocaleString()}</b><pre>{JSON.stringify(version.raw_structured_output, null, 2)}</pre></div>)}</details>}
      <div className="invoice-review-actions">{invoice.status === 'REVIEW_REQUIRED' && <><button className="outline-button" disabled={busy} onClick={() => void action('save')}>Save merchant corrections</button><button className="primary-button" disabled={busy || !extraction.reviewed_output || !validationPassed} onClick={() => void action('confirm')}>Confirm invoice</button><button className="text-button revoke-button" disabled={busy} onClick={() => void action('reject')}>Reject invoice</button></>}{invoice.status === 'CONFIRMED' && <div className="invoice-confirmed">Merchant confirmed {invoice.confirmed_at ? new Date(invoice.confirmed_at).toLocaleString() : ''}. Confirmed values are recorded separately from extraction output.</div>}{invoice.status === 'REJECTED' && <div className="invoice-warning">Invoice rejected. Historical extraction remains available.</div>}</div></>}
    </section>}
  </div>
}

function emptyLine(): InvoiceLine { return { description: null, product_code_or_hsn: null, quantity: null, unit: null, unit_price: null, taxable_amount: null, gst_rate: null, gst_amount: null, line_total: null, product_category: null, confidence: null } }
function originLabel(value: string | null | undefined, extracted: string | null | undefined, status: Invoice['status']) { if (status === 'CONFIRMED') return 'Merchant confirmed'; if (value === extracted) return extracted == null ? 'No AI value · check the original' : 'AI extracted'; return `Merchant edited · AI extracted: ${extracted ?? 'not provided'}` }
function formatCode(code: string) { return code.toLowerCase().replace(/_/g, ' ').replace(/\b\w/g, (x: string) => x.toUpperCase()) }
function formatValidationError(code: string) {
  if (code === 'CURRENCY_FORMAT_INVALID') return 'Currency format invalid — enter a 3-letter ISO 4217 code such as INR, USD, or EUR (₹, Rs., and Indian Rupees normalize to INR).'
  return formatCode(code)
}
function attemptStatusLabel(attempt: NonNullable<Invoice['extraction_attempts']>[number]) {
  if (attempt.is_fallback && attempt.status === 'FAILED') return 'FALLBACK FAILED'
  return attempt.status === 'SUCCESS' ? 'SUCCESS' : 'FAILED'
}
function attemptValidationLabel(status: string) {
  if (status === 'PASSED') return 'VALIDATION PASSED'
  if (status === 'FAILED') return 'VALIDATION FAILED'
  return 'SKIPPED'
}
function explainAttemptError(category: string) {
  const map: Record<string, string> = {
    provider_model_not_found: 'Configured model unavailable or retired',
    provider_auth_error: 'Provider authentication or API key failed',
    provider_quota_exceeded: 'Provider quota or rate limit exceeded',
    provider_malformed_request: 'Provider rejected request schema or payload',
    provider_http_error: 'Provider returned an HTTP error',
    provider_timeout: 'Provider request timed out',
    schema_validation_error: 'Extracted output failed schema validation',
  }
  return map[category] ?? category
}
