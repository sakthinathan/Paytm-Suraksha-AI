# Suraksha Intelligence Engine (SIE) — Architecture & Demo Guide

> **HACKATHON PROTOTYPE · TEAM DATA NOVA**  
> All insurance products, quotes, What-If scenarios, and simulated policies are **DEMO ONLY · SIMULATED · NON-BINDING · NO ACTIVE INSURANCE COVERAGE**.

## 1. Architecture Overview

```
Merchant Profile + Confirmed Invoices + Simulated Payment Events + Restocking Signals
  └─▶ Suraksha Intelligence Engine (app/services/intelligence_engine.py)
        ├─▶ Unified Merchant Intelligence Context (distinguishes historical purchases vs current stock)
        ├─▶ Explainable Risk Intelligence (8 non-actuarial categories)
        ├─▶ Explainable AI Risk Graph (EVIDENCE → ACTIVITY → EXPOSURE → CATEGORY → PRODUCT)
        └─▶ Catalogue-Grounded Recommendations (app/services/recommendations.py)
              ├─▶ Deterministic What-If Simulator (app/services/what_if_simulator.py)
              ├─▶ Multilingual RAG Copilot (app/services/rag_service.py + /api/v1/ai/merchant-assistant)
              └─▶ Deterministic Eligibility & Quote Preview (/api/v1/insurance/*)
```

## 2. AI vs Deterministic Responsibilities

| Capability | Owner | Notes |
| --- | --- | --- |
| Invoice extraction | Multimodal AI (OpenAI primary + Gemini fallback) | Requires `v2-multi-ai` consent for Gemini; human review mandatory |
| Line-item, subtotal & GST math | Deterministic Decimal (`validation.py`) | `sum(line_items) = subtotal`; `subtotal + taxes + charges = grand_total` |
| Purchase intelligence & risk graph | Deterministic (`intelligence_engine.py`) | Uses `CONFIRMED` invoices only; deduplicated by `file_sha256` |
| What-If scenario math | Deterministic (`what_if_simulator.py`) | `min(loss, limit) - deductible`; refuses unsupported categories |
| Multilingual explanations & RAG | LLM + BM25 RAG (`rag_service.py`) | Supports `en`, `ta`, `hi`, `kn`, `ml`, `te`; abstains when unsupported |
| Eligibility, premium & policy lifecycle | Deterministic (`eligibility/`, `simulations/`) | AI never invents premiums, coverage limits, or insurers |

## 3. RAG Document Sources & Abstention

- **Authorized sources only:** Active `InsuranceProductVersion` records (`DEMO_CATALOGUE`) and prototype guide chunks (`PROTOTYPE_GUIDE`).
- **Abstention:** Queries scoring below `min_score = 0.25` return `abstained = true` and `citations = []`, instructing the assistant not to fabricate policy wording.

## 4. Synthetic AI Evaluation (`GET /api/v1/admin/ai-evaluation`)

`app/services/ai_evaluation.py` executes 7 deterministic synthetic test cases in an isolated in-memory database (unconfirmed invoice exclusion, missing stock valuation, unavailable catalogue product handling, RAG abstention, unsupported What-If refusal, historical-vs-current-stock distinction, and `demo_invoice_01_simple.pdf` Decimal reconciliation).

## 5. Demo Scenario (`Demo Kirana Mart`) & Reset

1. Sign in as Merchant, complete profile (`business_type: kirana`), and grant all 4 consents (`invoice_processing` uses `v2-multi-ai`).
2. Upload `demo_invoice_01_simple.pdf`, run extraction, review (`₹20,540` subtotal + `₹1,027` GST = `₹21,567` grand total), and confirm.
3. Open **Protection intelligence** to inspect the Explainable Risk Graph, 8 risk assessments, and run a What-If scenario.
4. Open **Merchant AI Assistant**, pick any supported Indian language, and inspect RAG citations.
5. Open **Product catalogue & quotes** → generate an indicative quote → inspect simulated policy lifecycle.
6. Sign in as **Admin** → **AI Monitoring** → click **Run Synthetic AI Evaluation**.
7. To reset local demo state: run `python -m app.scripts.seed_demo` or recreate the disposable SQLite database.

## 6. Known Limitations

- Prototype catalogue covers illustrative Merchant Stock Protection and Goods-in-Transit concepts only; Business Interruption and Equipment Breakdown are transparently flagged as unavailable in the demo catalogue.
- Real underwriting, KYC, premium collection, policy issuance, and claims servicing remain the responsibility of a licensed insurer.
