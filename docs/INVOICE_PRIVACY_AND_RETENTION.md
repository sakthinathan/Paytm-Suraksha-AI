# Invoice Privacy, Data Retention and Deletion Controls

> **Disclaimer:** This document describes the technical privacy, retention, and deletion architecture of the **Paytm Suraksha AI (`suraksh(AI)`)** hackathon prototype by Team DATA NOVA. It does **not** constitute legal advice, legal certification, or regulatory approval.

## 1. Applicable Indian Legal Framework

### A. Digital Personal Data Protection (DPDP) Act, 2023 & DPDP Rules (Phased Commencement)
- **Scope:** Applies to processing of digital personal data in India. While B2B corporate/trade invoice figures are primarily business records, uploaded purchase invoices frequently contain personal data of sole proprietors, individual signatories, contact persons, or merchant owners (names, addresses, phone numbers, GSTINs linked to PAN).
- **Phased Commencement:** The DPDP Act, 2023 and its subordinate DPDP Rules follow a phased commencement schedule notified by the Central Government (including Consent Manager, Data Fiduciary obligations, retention/erasure timelines, and Data Protection Board procedures).
- **Prototype Alignment:**
  - **Consent & Notice:** Explicit, purpose-bound, versioned consent (`invoice_processing` `v1` and `v2-multi-ai` for multi-provider AI extraction) is enforced before upload, file download, extraction, review, or external AI transmission.
  - **Withdrawal:** Merchants can revoke consent at any time (`POST /api/v1/consents/{id}/revoke`), immediately blocking future uploads, downloads, and AI processing.
  - **Purpose Limitation & Erasure:** Retention categories, review dates, and an authorized deletion workflow (`DELETE /api/v1/invoices/{invoice_id}`) support erasure when operational purpose ends and no legal hold applies.

### B. Information Technology Act, 2000 & SPDI Rules, 2011
- Under Section 43A of the IT Act, 2000 and the Information Technology (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011 (SPDI Rules — pending supersession by DPDP Rules commencement), bodies corporate handling sensitive personal data must maintain reasonable security practices, publish privacy notices, obtain consent before disclosure to third parties, and restrict retention to the period necessary for lawful purpose.
- **Prototype Alignment:** Private bucket enforcement (zero public URLs), TLS in transit, service-role backend-only storage credentials, strict merchant isolation, and sanitized diagnostic logging (no raw invoice contents or secrets in logs).

### C. GST Merchant Recordkeeping Obligations vs. Platform Retention
- Under the CGST Act, 2017 (Section 36), **registered taxpayers (merchants)** are statutorily required to retain their books of account and tax invoices for **72 months (6 years)** from the due date of furnishing the annual return.
- **Critical Distinction:** That 6-year statutory obligation applies to the **merchant/taxpayer**, **not** automatically to a software platform or discovery prototype.
- Therefore, **Paytm Suraksha AI does NOT hardcode a 6-year platform retention period**. Instead, retention is **configurable by data category and operational purpose** via backend settings (`INVOICE_RETENTION_DAYS_UNCONFIRMED`, `INVOICE_RETENTION_DAYS_CONFIRMED`, `INVOICE_RETENTION_DAYS_DELETED_TOMBSTONE`), and merchants are reminded to retain their original statutory GST records independently.

## 2. Data Flow and External AI Processing

1. **Private Upload (`POST /api/v1/invoices/upload`):** Requires active `invoice_processing` consent. Validates MIME/magic bytes, file size (<= 10 MB), and PDF page count (<= 10 pages). Stores the raw document in a **private** Supabase Storage bucket (`public: false`) or restricted local directory (`0700`/`0600`). No public or unsigned URLs are generated.
2. **Backend-Only Authenticated Access (`GET /api/v1/invoices/{id}/file`):** Streams bytes only after verifying merchant ownership and active `invoice_processing` consent, with `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`.
3. **External AI Processing (`POST /api/v1/invoices/{id}/process`):**
   - Primary provider (`OPENAI_RESPONSES`) requires active `invoice_processing` consent.
   - Fallback provider (`GEMINI`) is invoked **only** when enabled, primary fails with an eligible error, and the merchant holds active **`v2-multi-ai`** multi-provider consent.
   - OpenAI requests explicitly set `store: false`. Neither OpenAI nor Gemini extraction calls opt into model training (`used_for_model_training: false` in platform policy).
4. **Data Minimization:** Only schema-defined invoice header and line-item fields are retained. Raw invoice contents, API keys, and Authorization headers are excluded from application logs and analytics dashboards.

## 3. Proposed Configurable Retention Schedule

| Data Category | Default Config Setting | Default Window | Purpose | Legal / Operational Basis |
|---|---|---|---|---|
| `unconfirmed_invoice` | `INVOICE_RETENTION_DAYS_UNCONFIRMED` | 90 days | Temporary private storage and AI-assisted merchant review | Merchant consent and review lifecycle |
| `confirmed_invoice` | `INVOICE_RETENTION_DAYS_CONFIRMED` | 365 days | Confirmed purchase intelligence and illustrative quote auditability | Merchant consent and quote traceability |
| `legal_obligation` | Legal hold flag (`legal_hold=true`) | Until hold released | Preservation during dispute, regulatory inquiry, or contractual obligation | Documented legal/contractual hold |
| `deleted_tombstone` | `INVOICE_RETENTION_DAYS_DELETED_TOMBSTONE` | 365 days | Minimal redacted record (`[DELETED]`) preserving FK integrity and audit trail | Accountability without retaining deleted invoice contents |

Every `Invoice` record stores `retention_category`, `retention_reason`, and `retention_review_at` so retention decisions are inspectable and auditable.

## 4. Deletion and Legal-Hold Process

1. **Legal-Hold Gate (`POST /api/v1/invoices/{id}/legal-hold`):** An invoice placed under legal hold (`legal_hold=true` with a documented `reason`) cannot be deleted (`409 Conflict`) until the hold is explicitly released.
2. **Authorized Deletion (`DELETE /api/v1/invoices/{id}`):**
   - Verifies authenticated merchant ownership and checks that `legal_hold` is `False` and status is not `PROCESSING`.
   - Deletes the private PDF/image object from Supabase Storage / local storage.
   - Deletes all associated `invoice_items` and `invoice_extractions` rows.
   - Redacts PII and document fields on `invoices` (`status='DELETED'`, `original_filename='[DELETED]'`, `reviewed_header=None`, `confirmed_header=None`, `rejection_reason=None`, tombstone `file_sha256`).
   - Preserves append-only `audit_logs` (`action='invoice.deleted'`) and `quote_decisions` references without retaining any deleted invoice contents.
3. **Backups & External Processors:**
   - OpenAI Responses API calls use `store=false` (no server-side prompt/file retention for training).
   - Database and object-storage backups are governed by infrastructure backup rotation windows; point-in-time recovery snapshots age out on the configured Supabase backup schedule.

## 5. Security Controls, Limitations & Open Questions for Legal Counsel

### Implemented Security Controls
- Encryption in transit via HTTPS/TLS (Vercel, Render, Supabase, OpenAI, Google GenAI) and encryption at rest in PostgreSQL / Supabase Storage.
- Supabase Storage bucket startup check verifying `public == false`; service-role key restricted to backend environment only.
- Strict merchant-level ownership checks (`merchant_id`) on every invoice endpoint.
- Append-only database triggers (`0007_append_only_history`) protecting `audit_logs` and `quote_decisions`.

### Known Limitations & Questions for Legal Counsel Review
1. **DPDP Rules Commencement Dates:** Confirm exact effective dates and erasure grace periods once all DPDP Rules phases are notified.
2. **Data Processing Agreements (DPAs):** Execute formal DPAs / Zero-Data-Retention addenda with OpenAI and Google Cloud/Gemini for production workloads, including cross-border transfer assessments under DPDP Act Section 16.
3. **Automated Retention Purge Job:** Currently `retention_review_at` is tracked per invoice and deletion is triggered via `DELETE /api/v1/invoices/{id}`; a scheduled background purge worker should be reviewed by counsel before enabling automatic deletion in production.
4. **Backup Purge SLA:** Confirm with counsel whether standard database backup aging (e.g., 7–30 days) satisfies DPDP erasure timelines when primary records and storage objects are deleted immediately.
