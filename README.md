# Paytm Suraksh(AI) — Merchant Protection Intelligence Platform

> **HACKATHON PROTOTYPE · TEAM DATA NOVA · PAYTM BUILD FOR INDIA (BENGALURU EDITION)**  
> **Not an official Paytm product.** This prototype uses synthetic merchant data, illustrative demo insurance products, and simulated policy records. It does not connect to live payment rails, collect premiums, perform insurer-approved underwriting, or issue real insurance policies.

## Table of Contents

- [Live Demo & Project Links](#live-demo--project-links)
- [1. Problem](#1-problem)
- [2. What Is Paytm Suraksha AI?](#2-what-is-paytm-suraksha-ai)
- [3. So What?](#3-so-what)
- [4. Now What?](#4-now-what)
- [5. Business Model](#5-business-model)
- [6. Existing Gap](#6-existing-gap)
- [7. What We Showcase](#7-what-we-showcase)
- [8. Solution](#8-solution)
- [9. Expected Impact](#9-expected-impact)
- [Project Architecture, Codebase & Core Implementation](#project-architecture-codebase--core-implementation)
  - [10. Technology Stack](#10-technology-stack)
  - [11. Repository Structure](#11-repository-structure)
  - [12. Core Backend Implementations](#12-core-backend-implementations)
  - [13. Core Frontend Implementations](#13-core-frontend-implementations)
  - [14. AI Architecture](#14-ai-architecture)
  - [15. Database Design & Migrations](#15-database-design--migrations)
- [Technical Documentation](#technical-documentation)
- [16. Demo Walkthrough](#16-demo-walkthrough)
- [17. Testing & Quality](#17-testing--quality)
- [18. Security, Limitations & Regulatory Boundaries](#18-security-limitations--regulatory-boundaries)
- [Local Setup, Demo Seeding & Deployment](#local-setup-demo-seeding--deployment)

---

# Live Demo & Project Links

| Resource | URL / Location | Status |
| --- | --- | --- |
| Live Frontend Application (Vercel) | https://paytm-suraksha-ai.vercel.app | LIVE |
| Backend API Base URL (Render) | https://suraksh-ai-api.onrender.com | LIVE |
| Backend Health / Readiness | https://suraksh-ai-api.onrender.com/health/ready | LIVE (`{"status":"ok","database":"connected"}`) |
| Swagger API Documentation | https://suraksh-ai-api.onrender.com/docs | LIVE |
| GitHub Repository | https://github.com/sakthinathan/Paytm-Suraksha-AI | LIVE |
| Technical Documentation | [Technical Documentation Hub](#technical-documentation) | LIVE |

> **Note:** Render Free Web Services spin down after inactivity (cold starts ~30–60 seconds). Runtime status labels are updated after live verification.

---

## 1. Problem

Small retail and kirana merchants operate with thin working-capital buffers while facing recurring operational exposures:

- Shop inventory and business assets are exposed to unexpected losses (fire, electrical faults, monsoon flooding, theft/burglary, spoilage).
- Merchants often have limited clarity on which insurance categories are relevant to their specific shop type.
- Policy terminology, deductibles, and exclusions are dense and difficult to understand.
- Traditional insurance discovery is disconnected from day-to-day business activity such as supplier restocking and purchase invoices.
- After an unexpected loss, unprotected merchants may rely on personal savings, working capital, or informal borrowing.

## 2. What Is Paytm Suraksha AI?

**Paytm Suraksh(AI)** is a context-aware **Merchant Protection Intelligence** and insurance discovery prototype built by **Team DATA NOVA**. With explicit merchant consent, it connects everyday business context (merchant profile, confirmed supplier invoices, and simulated restocking activity) to explainable risk insights, multilingual explanations, and deterministic illustrative quote previews.

It is an **independent hackathon prototype**, not an officially approved Paytm product or a licensed insurer.

## 3. So What?

- Business disruption or stock loss directly threatens a small merchant's daily income and working capital.
- Unclear insurance wording and hidden exclusions make protection decisions slow or intimidating.
- Generic product brochures fail to explain *why* a specific protection category matters to an individual shop.

## 4. Now What?

Paytm Suraksh(AI) demonstrates an explainable, consent-first approach:

- Capture merchant business context only with **explicit, purpose-specific consent**.
- Extract and reconcile supplier invoice details with **mandatory human review and confirmation** before using them downstream.
- Identify **potential business exposures** without fabricating actuarial scores or assuming historical purchases equal current stock.
- Explain **relevant protection categories** grounded in the actual versioned demo catalogue.
- Provide **plain-language multilingual explanations** in 6 languages while preserving exact untranslated legal terms.
- Allow merchants to explore **deterministic What-If scenarios**, **illustrative products**, and **exclusions**.

## 5. Business Model

> **Proposed Model Only:** The B2B2C model below describes a potential future commercial route and is **not** a currently operational revenue stream.

- **Merchant-facing discovery:** Embedded protection intelligence and educational quote discovery inside a merchant workspace.
- **Authorised distribution partner:** Potential distribution through a licensed insurance broking entity (e.g., Paytm Insurance Broking), subject to regulatory approvals and partner agreements.
- **Permitted remuneration:** Potential commission or permitted distribution fee under applicable insurance regulations.
- **Licensed insurer responsibilities:** Underwriting, risk acceptance, pricing, policy issuance, servicing, and claims remain strictly with the licensed insurer.

## 6. Existing Gap

- Insurance discovery is often separate from a merchant's actual supplier purchases and restocking workflows.
- Generic product summaries rarely connect to the specific goods a merchant stocks.
- Exclusions, deductibles, and claim documentation requirements are hard to parse for first-time buyers.
- Merchants benefit from contextual, evidence-grounded, multilingual explanations rather than static forms.

## 7. What We Showcase

Implemented capabilities in the current prototype:

1. **Merchant Registration, Authentication & Consent Management** (Supabase Auth + local demo mode, explicit `v2-multi-ai` multi-provider consent upgrade & revocation).
2. **Simulated Payment Events & Deterministic Restocking Signals** (`SIMULATOR` source disclosure, configurable rule thresholds).
3. **Private Invoice Upload, AI Extraction & Merchant Review** (OpenAI primary + Google Gemini fallback, Decimal reconciliation, mandatory human confirmation).
4. **Suraksha Intelligence Engine (SIE)** (normalized merchant context distinguishing historical confirmed purchases from current inventory).
5. **Explainable AI Risk Graph** (interactive `EVIDENCE → ACTIVITY → EXPOSURE → CATEGORY → PRODUCT` explorer).
6. **Deterministic What-If Insurance Simulator** (catalogue-bounded payout math and explicit refusal when unsupported).
7. **Six-Language RAG Merchant Copilot** (`en`, `ta`, `hi`, `kn`, `ml`, `te` with `DEMO_CATALOGUE` / `PROTOTYPE_GUIDE` citations, abstention, and preserved legal terms).
8. **Versioned Illustrative Insurance Catalogue** (`Merchant Stock Protection`, `Goods-in-Transit Protection`).
9. **Deterministic Eligibility & Indicative Non-Binding Quote Previews** (with simulated policy lifecycle history).
10. **Merchant Discovery & Recommendation Feedback Loop** (`Useful` / `Report irrelevant` + discovery survey + Admin aggregated summary).
11. **Ten-Category Synthetic AI Trust & Evaluation Engine** (reconciliation, GSTIN, grounding, citations, abstention, consent, isolation, fallback).
12. **Role-Aware Multi-Portal Architecture** (Merchant Portal, Consumer Phase 2 educational placeholder, and Admin Operations Portal).

## 8. Solution

**End-to-End Merchant Journey:**

`Merchant onboarding` → `Explicit consent` → `Merchant activity context` → `Invoice intelligence` → `Merchant confirmation` → `Protection Intelligence` → `Explainable Risk Graph` → `Product discovery` → `What-If scenarios` → `Multilingual Copilot` → `Merchant feedback`

```mermaid
flowchart LR
  M["Merchant Portal (React + Vite)"] -->|HTTPS + JWT| API["FastAPI Backend"]
  API -->|Consent v2-multi-ai Gate| ORCH["Extraction Orchestrator"]
  ORCH -->|Primary| OAI["OpenAI Responses API"]
  ORCH -->|Eligible Fallback| GEM["Google Gemini (gemini-3.8-flash)"]
  ORCH --> VAL["Decimal Reconciliation & GSTIN Validation"]
  VAL -->|Merchant Confirmed Only| SIE["Suraksha Intelligence Engine"]
  SIE --> RG["Explainable Risk Graph"]
  SIE --> WIF["What-If Simulator"]
  SIE --> RAG["BM25 RAG + 6-Language Copilot"]
  SIE --> QUOTE["Deterministic Eligibility & Quote Preview"]
```

## 9. Expected Impact

- **Improve awareness** of potential business exposures tied to real supplier purchases.
- **Simplify insurance language** across 6 Indian/English languages without distorting legal terms.
- **Increase discovery relevance** by matching confirmed business categories to available catalogue products.
- **Reduce friction** in understanding exclusions, deductibles, and missing information before quoting.
- **Validate with real merchants** via a structured 45-day pilot and 10–20 merchant field interview protocol.

> **Targets vs Measured Results:** Pilot metrics (70% onboarding completion, 80% invoice review completion, 100% evidence-backed recommendations, 0 unsupported claims, 70% usefulness rating, 30% faster exclusion understanding) are **proposed 45-day pilot targets**, not live field results. See [Business Impact & Pilot Plan](docs/BUSINESS_IMPACT_AND_PILOT.md).

---

# Project Architecture, Codebase & Core Implementation

## 10. Technology Stack

| Layer | Technologies Implemented |
| --- | --- |
| **Frontend** | React 19, TypeScript 5.9, Vite 8, Lucide React (`lucide-react`) |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2 & `pydantic-settings`, Uvicorn, `httpx` |
| **Database & Migrations** | SQLAlchemy 2.0, Alembic (`0001`–`0010`), PostgreSQL 16 (`psycopg`), SQLite (local dev/tests) |
| **Authentication & Authorisation** | Supabase Auth (JWT via JWKS / HS256 using `PyJWT`), explicit development-only identity mode, role-based access (`MERCHANT`, `CONSUMER`, `ADMIN`) |
| **AI & LLM Providers** | OpenAI Responses API (`httpx`), Google Gemini via official `google-genai` SDK (`gemini-3.8-flash` default), explicit `MOCK_PROVIDER` for `AI_MODE=simulated` |
| **Invoice Processing & Storage** | Private Supabase Storage / owner-only local storage, `pypdf`, `Pillow`, SHA-256 deduplication & integrity checks |
| **Testing & Quality Assurance** | `pytest`, `ruff`, `vitest`, `@testing-library/react`, Playwright E2E, `npm audit` |
| **Deployment & Hosting** | Vercel Hobby (`frontend/vercel.json`), Render Free Web Service (`render.yaml`), Supabase Free (PostgreSQL + Auth + private Storage) |

## 11. Repository Structure

```text
.
├── .github/workflows/quality.yml       # CI: Ruff, SQLite & PostgreSQL 16 pytest, TS/Vite build, Vitest, Playwright E2E, npm audit
├── backend/
│   ├── app/
│   │   ├── api/                        # FastAPI routers (auth_roles, merchants, consents, events, invoices, insurance, simulations, ai, consumer, admin)
│   │   ├── core/                       # Settings validation, SQLAlchemy engine, JWT auth/RBAC, rate limiting, metrics
│   │   ├── models/                     # ORM models (merchant, consent, events, invoices, insurance, feedback, platform)
│   │   ├── schemas/                    # Pydantic v2 request/response contracts
│   │   └── services/                   # Business logic: SIE, recommendations, What-If, RAG, AI evaluation, extraction orchestrator, eligibility, simulations
│   ├── migrations/versions/            # Alembic revisions 0001 through 0010
│   └── tests/                          # Unit, API, security, PostgreSQL integration & AI evaluation tests
├── frontend/
│   ├── src/
│   │   ├── components/                 # Reusable UI & domain components (BrandLockup, InvoiceTools, IntelligenceHub, InsuranceInsightsCard, MerchantAssistant, etc.)
│   │   ├── pages/                      # LandingPage, App (Merchant), ConsumerPortal, AdminPortal
│   │   ├── services/                   # Typed API client & Supabase auth service
│   │   └── types/                      # TypeScript domain contracts
│   └── e2e/                            # Playwright specs (demo-journey, responsive, account-menu, session-stability, brand-contrast)
├── docs/                               # HLD, LLD, API Spec, ERD, AI Architecture, Pilot, RLS, Evaluation & Demo scripts
├── render.yaml                         # Render Free Web Service blueprint
├── .env.example                        # Local development environment template
└── .env.staging.example                # Staging PostgreSQL/Supabase/AI template
```

## 12. Core Backend Implementations

| Capability | Primary Source Modules |
| --- | --- |
| **Auth, JWT & RBAC** | [auth.py](backend/app/core/auth.py), [auth_roles.py](backend/app/api/auth_roles.py) |
| **Merchant Profile & Ownership Isolation** | [merchant_service.py](backend/app/services/merchant_service.py), [merchants.py](backend/app/api/merchants.py) |
| **Consent Management & `v2-multi-ai` Upgrade** | [consent_service.py](backend/app/services/consent_service.py), [consents.py](backend/app/api/consents.py), [consent.py](backend/app/schemas/consent.py) |
| **Simulated Payment Events & Restocking Rules** | [events/service.py](backend/app/services/events/service.py), [events/rules.py](backend/app/services/events/rules.py), [events.py](backend/app/api/events.py) |
| **Private Invoice Storage & Extraction Orchestration** | [storage.py](backend/app/services/invoices/storage.py), [orchestrator.py](backend/app/services/invoices/providers/orchestrator.py), [multimodal_provider.py](backend/app/services/invoices/providers/multimodal_provider.py), [gemini_provider.py](backend/app/services/invoices/providers/gemini_provider.py) |
| **GSTIN, Decimal Reconciliation & Merchant Review** | [validation.py](backend/app/services/invoices/validation.py), [invoices/service.py](backend/app/services/invoices/service.py), [invoices.py](backend/app/api/invoices.py) |
| **Insurance Catalogue, Eligibility & Quote Math** | [eligibility/service.py](backend/app/services/eligibility/service.py), [eligibility/rules.py](backend/app/services/eligibility/rules.py), [eligibility/pricing.py](backend/app/services/eligibility/pricing.py), [insurance.py](backend/app/api/insurance.py) |
| **Simulated Policy Lifecycle** | [simulations/service.py](backend/app/services/simulations/service.py), [simulations.py](backend/app/api/simulations.py) |
| **Suraksha Intelligence Engine & Risk Graph** | [intelligence_engine.py](backend/app/services/intelligence_engine.py), [recommendations.py](backend/app/services/recommendations.py) |
| **What-If Insurance Simulator** | [what_if_simulator.py](backend/app/services/what_if_simulator.py) |
| **RAG Retrieval & Multilingual Copilot** | [rag_service.py](backend/app/services/rag_service.py), [ai/service.py](backend/app/services/ai/service.py), [ai.py](backend/app/api/ai.py) |
| **Merchant Feedback & Admin Aggregation** | [merchants.py](backend/app/api/merchants.py), [admin.py](backend/app/api/admin.py) |
| **10-Category Synthetic AI Evaluation** | [ai_evaluation.py](backend/app/services/ai_evaluation.py) |

## 13. Core Frontend Implementations

| Feature | Component / Page |
| --- | --- |
| **Public Landing Page & Interactive Walkthrough** | [LandingPage.tsx](frontend/src/pages/LandingPage.tsx), [BrandLockup.tsx](frontend/src/components/BrandLockup.tsx) |
| **Authentication & Portal Role Selection** | [AuthScreen.tsx](frontend/src/components/AuthScreen.tsx), [auth.ts](frontend/src/services/auth.ts) |
| **Merchant Portal Shell & Dashboard** | [App.tsx](frontend/src/pages/App.tsx), [DemoWalkthrough.tsx](frontend/src/components/DemoWalkthrough.tsx), [AIStatusCard.tsx](frontend/src/components/AIStatusCard.tsx) |
| **Consent Preferences & History (`v1` → `v2-multi-ai`)** | [ConsentPreferences.tsx](frontend/src/components/ConsentPreferences.tsx), [ConsentHistory.tsx](frontend/src/components/ConsentHistory.tsx) |
| **Invoice Upload, Reconciliation & Review** | [InvoiceTools.tsx](frontend/src/components/InvoiceTools.tsx) |
| **Protection Intelligence, Risk Graph & What-If** | [IntelligenceHub.tsx](frontend/src/components/IntelligenceHub.tsx) |
| **Insurance Insights & Feedback Controls** | [InsuranceInsightsCard.tsx](frontend/src/components/InsuranceInsightsCard.tsx) |
| **Multilingual Copilot & RAG Citations** | [MerchantAssistant.tsx](frontend/src/components/MerchantAssistant.tsx) |
| **Product Catalogue, Quotes & Simulated Policies** | [InsuranceTools.tsx](frontend/src/components/InsuranceTools.tsx), [SimulationWorkspace.tsx](frontend/src/components/SimulationWorkspace.tsx) |
| **Admin Operations, Eval & Feedback Dashboard** | [AdminPortal.tsx](frontend/src/pages/AdminPortal.tsx) |
| **Consumer Portal (Phase 2 Educational Placeholder)** | [ConsumerPortal.tsx](frontend/src/pages/ConsumerPortal.tsx) |

## 14. AI Architecture

- **Provider abstraction:** `AIService` ([ai/service.py](backend/app/services/ai/service.py)) separates `AI_MODE=real` (OpenAI primary + configured Gemini fallback) from explicit `AI_MODE=simulated` (`MOCK_PROVIDER`). Real mode never silently falls back to mock extraction.
- **Invoice extraction fallback:** `InvoiceExtractionOrchestrator` ([orchestrator.py](backend/app/services/invoices/providers/orchestrator.py)) runs OpenAI first, and triggers at most one bounded Google Gemini (`gemini-3.8-flash` default) attempt only for eligible errors (timeout, HTTP 5xx, empty/malformed output, schema error) when `INVOICE_EXTRACTION_FALLBACK_ENABLED=true`, `GEMINI_API_KEY` is configured, and the merchant holds active `v2-multi-ai` consent.
- **Deterministic validation & human review:** Extracted JSON is parsed with `parse_float=Decimal`, validated via `InvoiceDocumentData`, and reconciled with `Decimal` arithmetic (`sum(line_items) = subtotal`, `subtotal + taxes + charges = grand_total`). Fictional demo GSTIN placeholders emit non-blocking warnings; real invalid GSTINs block confirmation until corrected.
- **Catalogue-grounded RAG & abstention:** `retrieve_relevant_chunks()` ([rag_service.py](backend/app/services/rag_service.py)) scores authorized `DEMO_CATALOGUE` and `PROTOTYPE_GUIDE` chunks via BM25, attaches explicit citations, and abstains (`abstained=true`) when no section meets the threshold.
- **Multilingual Copilot:** Supports `en`, `ta`, `hi`, `kn`, `ml`, and `te` while preserving untranslated legal terms (`Sum Insured`, `Deductible`, `DEMO ONLY`, `NON-BINDING`).
- **Synthetic evaluation:** `run_synthetic_evaluation()` ([ai_evaluation.py](backend/app/services/ai_evaluation.py)) evaluates 10 synthetic safety/grounding scenarios; synthetic results verify deterministic guardrails and do not claim live production model accuracy.

## 15. Database Design & Migrations

Alembic revisions (`0001`–`0010`) manage schema evolution across SQLite and PostgreSQL 16:

- **Merchants & Identity:** `merchants`, `user_roles`, `consumer_profiles` (`0001`, `0002`, `0008`).
- **Consent & Audit:** `consents` (partial unique active-consent index), `audit_logs`, `platform_audit_logs` (`0002`, `0007`, `0008`).
- **Events & Restocking:** `payment_events`, `risk_events`, `event_rule_versions`, `event_suppressions` (`0003`).
- **Invoices & Extractions:** `invoices` (unique `(merchant_id, file_sha256)`), `invoice_extractions` (versioned + `primary_provider`/`fallback_used`), `invoice_items`, `invoice_extraction_attempts` (`0004`, `0009`).
- **Catalogue, Quotes & Simulated Policies:** `insurance_products`, `insurance_product_versions`, `eligibility_rule_versions`, `quote_decisions`, `quote_previews`, `simulated_policies`, `simulated_policy_events`, `simulation_confirmations` (`0005`, `0006`).
- **Merchant Feedback:** `merchant_feedback` (`0010`).
- **Append-Only Protections:** Migration `0007_append_only_history` enforces append-only triggers on `audit_logs` and `simulated_policy_events`. Simulated policy records are **not** real insurance policies.

See [Database ERD](docs/DATABASE_ERD.md) and [migrations/versions](backend/migrations/versions).

---

# Technical Documentation

| Document | Purpose | Link |
| --- | --- | --- |
| **HLD** | High-Level Design, system architecture & component responsibilities | [docs/HLD.md](docs/HLD.md) |
| **LLD** | Low-Level Design & detailed implementation decisions | [docs/LLD.md](docs/LLD.md) |
| **API Specification** | Backend endpoints & API contracts | [docs/API_SPEC.md](docs/API_SPEC.md) |
| **Database ERD** | Database entities, relationships & schema | [docs/DATABASE_ERD.md](docs/DATABASE_ERD.md) |
| **Implementation Plan** | Development phases & delivered capabilities | [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) |
| **AI Architecture** | AI providers, orchestration, RAG & evaluation | [docs/AI_ARCHITECTURE.md](docs/AI_ARCHITECTURE.md) |
| **Suraksha Intelligence Guide** | SIE schema, Risk Graph, What-If & demo reset | [docs/SURAKSHA_INTELLIGENCE_ARCHITECTURE.md](docs/SURAKSHA_INTELLIGENCE_ARCHITECTURE.md) |
| **Production Readiness** | Security, deployment blockers & operational readiness | [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md) |
| **Responsible AI & RLS** | Consent, privacy, isolation, RLS policies & AI controls | [docs/RESPONSIBLE_AI_AND_RLS.md](docs/RESPONSIBLE_AI_AND_RLS.md) |
| **Business Impact & Pilot** | Business model, proposed 45-day pilot & budget model | [docs/BUSINESS_IMPACT_AND_PILOT.md](docs/BUSINESS_IMPACT_AND_PILOT.md) |
| **Demo & Pitch Script** | 2-min pitch, 5-min 12-step technical demo & diagrams | [docs/DEMO_AND_PITCH_SCRIPT.md](docs/DEMO_AND_PITCH_SCRIPT.md) |
| **Merchant Interview Template** | 10–20 real merchant field discovery questionnaire | [docs/MERCHANT_INTERVIEW_TEMPLATE.md](docs/MERCHANT_INTERVIEW_TEMPLATE.md) |
| **Judge Scoring Report** | Before/after rubric scoring & evidence | [docs/FINAL_JUDGE_SCORING_REPORT.md](docs/FINAL_JUDGE_SCORING_REPORT.md) |
| **Free Cloud Deployment** | Vercel, Render & Supabase deployment guide | [docs/FREE_CLOUD_DEPLOYMENT.md](docs/FREE_CLOUD_DEPLOYMENT.md) |

---

# 16. Demo Walkthrough

All demo records (`Demo Kirana Mart`, `DEMO-INV-2026-001`) are **synthetic / simulated**:

1. Open `/` and click **Explore Merchant Protection** (or **Sign In**).
2. Register/login as a **Merchant** and complete profile (`business_type: kirana`).
3. Grant all 4 consents (`invoice_processing` records version `v2-multi-ai`).
4. Trigger a simulated payment event (`SIMULATOR`) and inspect deterministic restocking detection.
5. Upload `demo_invoice_01_simple.pdf`, run AI extraction, and review `₹20,540` subtotal + `₹1,027` GST = `₹21,567` grand total.
6. Confirm the invoice, then open **Protection intelligence** to explore the **Explainable AI Risk Graph** and **What-If Simulator**.
7. Open **Merchant AI Assistant**, choose a language (`en`, `ta`, `hi`, `kn`, `ml`, `te`), and inspect RAG citations.
8. Open **Product catalogue & quotes** to generate an indicative non-binding quote and inspect simulated policy history.
9. Submit recommendation feedback (`Useful` / `Report irrelevant`) and inspect Admin **AI Monitoring** (`Run Synthetic AI Evaluation`).

Playwright screenshots are stored under [docs/screenshots](docs/screenshots). Full script: [Demo & Pitch Script](docs/DEMO_AND_PITCH_SCRIPT.md).

# 17. Testing & Quality

GitHub Actions ([quality.yml](.github/workflows/quality.yml)) runs on every pull request and push to `main`:

- **Backend:** `ruff check app migrations tests`, SQLite & PostgreSQL 16 Alembic migrations (`0001`–`0010`), and `pytest` (including PostgreSQL integration tests).
- **Frontend:** `tsc -b && vite build`, `vitest`, Playwright E2E across mobile (`390×844`), tablet (`768×1024`), and desktop (`1280×900`), and `npm audit --omit=dev`.
- **Latest `main` CI:** [GitHub Actions Workflows](https://github.com/sakthinathan/Paytm-Suraksha-AI/actions) (commit `6fef50d` passed).

# 18. Security, Limitations & Regulatory Boundaries

- Independent hackathon prototype by Team DATA NOVA; **not** an official Paytm product.
- No proprietary Paytm merchant data, live insurer integrations, insurer-approved underwriting/pricing, premium collection, checkout, or real policy issuance.
- Consumer portal (`/consumer`) is a Phase 2 educational placeholder only.
- Consent revocation immediately blocks future processing; cross-merchant access is enforced server-side (`403`/`404`); private invoice storage uses SHA-256 verification and never exposes service-role or AI keys to the browser.

---

# Local Setup, Demo Seeding & Deployment

### Backend Setup
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .\.venv\Scripts\activate
pip install -e '.[dev]'
cp ../.env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```
- Local health: `http://localhost:8000/health/ready` · Swagger: `http://localhost:8000/docs`.
- For local identity without Supabase, set `DEV_AUTH_ENABLED=true` (`APP_ENV=development` only) and `VITE_DEV_AUTH_ENABLED=true`.
- For real AI extraction, set `AI_MODE=real`, `INVOICE_EXTRACTION_PROVIDER=openai`, `OPENAI_API_KEY`, `INVOICE_EXTRACTION_MODEL`, and optionally `INVOICE_EXTRACTION_FALLBACK_ENABLED=true`, `GEMINI_API_KEY`, `GEMINI_INVOICE_EXTRACTION_MODEL=gemini-3.8-flash`.

### Frontend Setup
```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```
- Runs at `http://localhost:5173`. Never place `SUPABASE_SERVICE_ROLE_KEY`, `OPENAI_API_KEY`, or `GEMINI_API_KEY` in `VITE_*` variables.

### Synthetic Demo Seeding & Reset
```bash
cd backend
.venv/bin/python -m app.demo_seed seed
.venv/bin/python -m app.demo_seed status
```
Reset disposable local SQLite DB:
```bash
rm -f backend/suraksha.db && cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -m app.demo_seed seed
```

### Verification Commands
```bash
cd backend && .venv/bin/ruff check app migrations tests && .venv/bin/pytest -q
cd frontend && npm test -- --reporter=dot && npm run build && npm run test:e2e && npm audit --omit=dev
```

### Staging Preflight & Free Cloud Deployment
```bash
cd backend
.venv/bin/python -m app.preflight --check-db
.venv/bin/python scripts/staging_smoke_test.py --base-url https://<staging-host>
```
See [Free Cloud Deployment](docs/FREE_CLOUD_DEPLOYMENT.md) and [Production Readiness](docs/PRODUCTION_READINESS.md).
