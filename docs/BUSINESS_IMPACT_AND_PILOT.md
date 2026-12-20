# Business Impact, Regulatory Route & 45-Day Pilot Plan

> **Prototype Disclaimer:** Paytm Suraksh(AI) is an independent hackathon prototype by Team DATA NOVA. It is not an officially approved Paytm product, has no access to proprietary Paytm merchant data, and has no live insurer integration. All market capture figures below are **planning assumptions** for pilot sizing, not verified adoption metrics.

## 1. Market & Bottom-Up Addressable Market Methodology

- **Target segment:** Independent retail & kirana merchants in India (shops managing recurring supplier restocking invoices and physical store inventory).
- **Bottom-up sizing formula (planning model, not verified stats):**
  - `Addressable Merchants (SAM) = Urban/Semi-Urban Digitally Active Retail Merchants × Consent & Invoice-Upload Readiness Rate`
  - `12–24 Month Capture (SOM) = Pilot Conversion Funnel (Onboarded × Invoice Confirmed × Quote Previewed × Insurer Referral)`
- **Geographic launch assumption:** Start in 2–3 dense urban retail clusters (e.g., Bengaluru and Pune) where digital supplier invoicing and smartphone usage are high before expanding to Tier-2 cities.

## 2. Why Paytm (Potential Strategic Advantage)

If pursued through an authorized partnership:
- **Merchant distribution:** Existing merchant footprint where shop owners already manage daily payments.
- **Consented business context:** With explicit merchant opt-in, supplier payment and invoice workflows could surface protection at the exact moment of restocking.
- **Distribution ecosystem:** Existing licensed insurance distribution entities (such as Paytm Insurance Broking) can sit between merchant discovery and licensed insurers.
- *Boundary:* This prototype uses synthetic data only and claims zero access to proprietary Paytm data or APIs.

## 3. Regulatory & Partner Route

| Responsibility | Owner | Prototype Status |
| --- | --- | --- |
| Discovery, consent UX & AI explanation | Suraksh(AI) / Distribution Interface | Implemented (Demo/Simulated) |
| Regulated insurance broking & disclosures | Licensed Broker (e.g., Paytm Insurance Broking) | Not integrated |
| Underwriting & risk acceptance | Licensed Insurer | Not integrated |
| Pricing, policy issuance & endorsements | Licensed Insurer | Deterministic demo math only |
| Claims assessment & settlement | Licensed Insurer | Not integrated |

- **Mandatory customer disclosures:** `DEMO ONLY`, `SIMULATED`, `NON-BINDING`, `NO ACTIVE INSURANCE COVERAGE`.
- **Open compliance questions for pilot:** IRDAI sandbox/broking sign-off on AI-assisted pre-quote summaries, regional language disclosure parity, and invoice retention limits.

## 4. 45-Day Pilot Plan

### Timeline
- **Days 1–7 (Recruitment & Consent):** Recruit 20–30 volunteer merchants; obtain explicit bilingual consent.
- **Days 8–14 (Onboarding):** Merchant profile setup and discovery questionnaire baseline.
- **Days 15–28 (Workflow Testing):** Upload real/sample supplier invoices, test Gemini/OpenAI extraction, merchant review, and multilingual copilot.
- **Days 29–38 (Product Validation):** Review explainable risk graph, What-If scenarios, and broker-approved product summaries.
- **Days 39–45 (Evaluation & Decision):** Analyze usefulness ratings, irrelevant reports, latency, and decide Go / Redesign / Stop.

### Proposed Pilot Targets *(Targets Only — Not Actual Results)*
- **70%** onboarding completion
- **80%** invoice review & confirmation completion
- **100%** evidence-backed recommendations
- **0** unsupported insurance claims in the evaluation suite
- **70%** merchant usefulness rating (≥ 4/5)
- **30%** reduction in time to understand key exclusions vs static brochure

### Decision Gates
- **Success:** Meets ≥ 5 of 6 targets with zero consent/isolation defects → proceed to licensed insurer integration design.
- **Redesign:** Usefulness < 70% or high irrelevant-recommendation reports → refine category matching and language clarity.
- **Stop:** Any consent bypass, cross-merchant leak, or unmitigated hallucination in field testing.

## 5. Resource & Budget Model *(Unapproved Planning Estimate)*

- **Team roles:** 1 Full-Stack/Backend Engineer, 1 Frontend/UX Engineer, 1 AI/Evaluation Engineer, 1 Part-Time Insurance Domain Specialist, 1 Compliance Reviewer, 1 Field Researcher.
- **Infrastructure & APIs:** Render/Vercel staging or cloud tier, managed PostgreSQL (Supabase), private object storage, OpenAI + Gemini API token budget, and licensed insurer/broker sandbox partner dependency.
