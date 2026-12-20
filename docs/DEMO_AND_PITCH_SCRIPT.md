# Demo Script, Pitch & Architecture Diagrams

## 1. Two-Minute Hackathon Pitch

1. **Hook (20s):** "India's small kirana and retail merchants buy ₹20,000–₹2,00,000 of stock every week, yet most don't know which risks threaten their shop or how insurance applies to them."
2. **Solution (40s):** "Paytm Suraksh(AI) turns consented supplier invoices and payment activity into explainable protection insights. Multimodal AI (OpenAI primary + Gemini 3.8 Flash fallback) extracts and reconciles invoices; our **Suraksha Intelligence Engine** links confirmed purchases to an **Explainable Risk Graph**, **What-If Simulator**, and **6-language RAG Copilot**."
3. **Trust & Differentiation (40s):** "AI never invents premiums, coverage, or payouts. Every number comes from deterministic Decimal rules, every recommendation cites authorized catalogue terms, and every external AI call is gated by explicit `v2-multi-ai` consent."
4. **Close (20s):** "Demo-ready, tested across 138+ backend and 46+ frontend tests, and architected for a 45-day licensed-partner pilot."

## 2. Five-Minute Technical Demo (12 Steps)

1. **Landing Page (`/`):** Show Hero, 7-step flow, and `Demo Kirana Mart` interactive walkthrough.
2. **Registration & Consent (`/register` → `/merchant`):** Create merchant profile (`kirana`) and grant all 4 consents (`v2-multi-ai` for `invoice_processing`).
3. **Simulated Payment Event:** Trigger a synthetic supplier payment event (`SIMULATOR` badge).
4. **Restocking Detection:** Show deterministic rule evaluation.
5. **Invoice Upload & Extraction:** Upload `demo_invoice_01_simple.pdf`; show OpenAI/Gemini extraction + provider badge.
6. **Reconciliation & Review:** Verify `₹20,540` subtotal + `₹1,027` CGST/SGST = `₹21,567` grand total, fictional GSTIN notice, and click **Confirm invoice**.
7. **Protection Intelligence:** Inspect the **Explainable AI Risk Graph** (click nodes for evidence) and 8 non-actuarial risk assessments.
8. **What-If Simulator:** Run `stock_damage` (`₹200,000` loss → `₹199,000` illustrative payable) and `business_interruption` (explicitly unsupported in demo catalogue).
9. **Multilingual RAG Copilot:** Switch to Tamil/Hindi, ask about exclusions, and inspect RAG citations + `untranslated_terms`.
10. **Catalogue & Deterministic Quote:** Generate an indicative non-binding quote and inspect exclusions.
11. **Feedback & Consent History:** Submit `"Useful"` or `"Report irrelevant"` feedback and inspect Consent History (`v2-multi-ai`).
12. **Admin Portal (`/admin`):** Run **10-Category Synthetic AI Evaluation** (`10/10`) and view Aggregated Merchant Feedback.

## 3. Architecture & AI Workflow Diagrams

```mermaid
flowchart LR
  M["Merchant Portal (React/Vite)"] -->|HTTPS + JWT| API["FastAPI Backend"]
  API -->|Consent v2-multi-ai Gate| ORCH["Extraction Orchestrator"]
  ORCH -->|Primary| OAI["OpenAI Responses API"]
  ORCH -->|Eligible Failure Fallback| GEM["Google Gemini (gemini-3.8-flash)"]
  ORCH --> VAL["Decimal Reconciliation & Validation"]
  VAL -->|Merchant Confirmed Only| SIE["Suraksha Intelligence Engine"]
  SIE --> RG["Explainable Risk Graph"]
  SIE --> WIF["Deterministic What-If Simulator"]
  SIE --> RAG["BM25 RAG + 6-Lang Copilot"]
```

## 4. Demo Reset & Backup Video Plan

- **Reset local demo DB:** `cd backend && rm -f suraksha.db && .venv/bin/alembic upgrade head && .venv/bin/python -m app.scripts.seed_demo`
- **Backup plan:** Record a 3-minute 1080p screen capture of Steps 1–12 in staging (`https://paytm-suraksha-ai.vercel.app`) prior to judging in case venue Wi-Fi or external API quotas throttle.
