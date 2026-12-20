# Responsible AI, Security & PostgreSQL RLS Guide

## 1. Responsible AI Controls Implemented

- **Purpose-specific consent:** Separate consent types (`payment_event_processing`, `restocking_detection`, `invoice_processing`, `insurance_offer_notifications`), none preselected. Multi-provider AI (`OpenAI` + `Google Gemini` fallback) explicitly requires `v2-multi-ai` consent; legacy `v1` blocks Gemini with `MULTI_PROVIDER_CONSENT_REQUIRED`.
- **Human-in-the-loop review:** AI-extracted invoice values are stored separately (`raw_structured_output`) from `reviewed_output` and `confirmed_header`; confirmation is blocked until the merchant reviews and resolves validation errors.
- **Grounding & abstention:** RAG retrieves only authorized `DEMO_CATALOGUE` and `PROTOTYPE_GUIDE` chunks, cites `doc_id` + `section` + `version`, and sets `abstained=true` when unsupported.
- **Multilingual transparency:** Supports `en`, `ta`, `hi`, `kn`, `ml`, `te` and preserves untranslated legal/catalogue terms (`Sum Insured`, `Deductible`, `DEMO ONLY`, `NON-BINDING`) explicitly in `untranslated_terms`.
- **Append-only audit trail:** Migration `0007_append_only_history` protects `audit_logs` and `simulated_policy_events` from `UPDATE`/`DELETE` in PostgreSQL.

## 2. Database Row-Level Security (RLS) Analysis

- **Current architecture:** The frontend **never** connects directly to PostgreSQL or Supabase PostgREST. All data access goes through the FastAPI backend, which verifies Supabase JWTs (`app/core/auth.py`), enforces merchant ownership (`Merchant.auth_user_id == user.id`), and enforces consent before returning or mutating rows.
- **Defense-in-depth RLS reference policies (for Supabase PostgreSQL if PostgREST is exposed):**
  ```sql
  ALTER TABLE merchants ENABLE ROW LEVEL SECURITY;
  ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
  ALTER TABLE consents ENABLE ROW LEVEL SECURITY;
  ALTER TABLE merchant_feedback ENABLE ROW LEVEL SECURITY;

  CREATE POLICY merchant_owner_select ON merchants
    FOR SELECT USING (auth_user_id = auth.uid());

  CREATE POLICY invoice_owner_all ON invoices
    FOR ALL USING (
      merchant_id IN (SELECT id FROM merchants WHERE auth_user_id = auth.uid())
    );
  ```
  *Note:* FastAPI connects via a dedicated non-superuser PostgreSQL runtime role (`DATABASE_URL`); direct client database access remains disabled (`SUPABASE_SERVICE_ROLE_KEY` is backend-only).

## 3. Data Retention, Deletion & Backup Recovery

- **Private invoice storage:** Stored in private bucket `invoices-demo` (no public URLs); integrity verified via SHA-256 on download.
- **Backup & recovery:** Run `pg_dump --format=custom` before schema upgrades (`alembic upgrade head`), verify restore into an isolated test DB, and run `alembic current` + `/health/ready`.
