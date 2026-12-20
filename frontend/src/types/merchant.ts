export type Merchant = {
  id: string
  auth_user_id: string | null
  owner_name: string
  business_name: string
  business_type: string
  phone: string
  email: string | null
  preferred_language: string
  city: string | null
  state: string | null
  status: string
  created_at: string
  updated_at: string
}

export type MerchantCreate = Pick<Merchant, 'owner_name' | 'business_name' | 'business_type' | 'phone' | 'email' | 'preferred_language' | 'city' | 'state'>
export type MerchantUpdate = Partial<MerchantCreate>

export type ConsentType = 'payment_event_processing' | 'restocking_detection' | 'invoice_processing' | 'insurance_offer_notifications'
export type ConsentRecord = {
  id: string
  merchant_id: string
  consent_type: ConsentType
  purpose: string
  status: 'granted' | 'revoked'
  consent_text_version: string
  granted_at: string
  revoked_at: string | null
  created_at: string
}
export type CurrentConsent = {
  consent_type: ConsentType
  purpose: string
  status: 'not_granted' | 'granted' | 'revoked'
  current_record: ConsentRecord | null
  current_version?: string | null
  latest_version?: string
  latest_disclosure?: string | null
  upgrade_required?: boolean
  multi_provider_authorized?: boolean
  provider_scope?: string[]
}

export type EventType = 'supplier_payment' | 'customer_payment' | 'refund' | 'cash_withdrawal' | 'utility_payment' | 'other'
export type PaymentCategory = 'inventory_restock' | 'inventory_purchase' | 'other'
export type PaymentEvent = {
  event_id: string
  merchant_id: string
  event_type: EventType
  amount: string
  currency: 'INR'
  category: PaymentCategory | null
  merchant_reference: string | null
  event_time: string
  source: 'SIMULATOR'
  description: string | null
  created_at: string
  latest_evaluation?: RiskEvent | null
}
export type RiskDecision = 'POTENTIAL_RESTOCKING' | 'NOT_ELIGIBLE' | 'SUPPRESSED' | 'CONSENT_REQUIRED'
export type RiskEvent = {
  risk_event_id: string
  merchant_id: string
  payment_event_id: string
  decision: RiskDecision
  eligible: boolean
  reason_codes: string[]
  suppression_reason: string | null
  rule_version: string
  rule_configuration: Record<string, unknown>
  evaluated_at: string
  created_at: string
}
export type EventSummary = { total_events: number; potential_opportunities: number; not_eligible: number; suppressed: number; consent_blocked_attempts: number }

export type InvoiceStatus = 'UPLOADED' | 'PROCESSING' | 'REVIEW_REQUIRED' | 'CONFIRMED' | 'FAILED' | 'REJECTED' | 'DELETED'
export type InvoiceLine = { description: string | null; product_code_or_hsn: string | null; quantity: string | null; unit: string | null; unit_price: string | null; taxable_amount: string | null; gst_rate: string | null; gst_amount: string | null; line_total: string | null; product_category: string | null; confidence: string | null }
export type InvoiceHeader = { supplier_name: string | null; supplier_gstin: string | null; invoice_number: string | null; invoice_date: string | null; merchant_name: string | null; merchant_gstin: string | null; currency: string | null; subtotal: string | null; taxable_amount: string | null; cgst: string | null; sgst: string | null; igst: string | null; other_charges: string | null; total_amount: string | null; purchase_category: 'inventory_restock' | 'inventory_purchase' | 'other' | null }
export type InvoiceData = { header: InvoiceHeader; items: InvoiceLine[] }
export type InvoiceValidation = { status: string; errors: string[]; warnings: string[]; differences: { field: string; extracted_value: string | null; calculated_value: string; difference: string }[] }
export type ExtractionAttempt = { id: string; invoice_id: string; extraction_id: string | null; extraction_version: number | null; provider: string; model: string; attempt_number: number; is_fallback: boolean; started_at: string; completed_at: string; status: string; error_category: string | null; validation_status: string; response_id: string | null; consent_text_version: string | null }
export type InvoiceExtraction = { extraction_id: string; extraction_version: number; provider: string; primary_provider?: string | null; fallback_used?: boolean; model: string; raw_structured_output: InvoiceData; reviewed_output: InvoiceData | null; metadata: { provider: string; model: string; extraction_status: string; primary_provider?: string | null; fallback_used?: boolean; schema_validation_status?: string; overall_confidence: string | null; field_confidence: Record<string, string>; warnings: string[]; extracted_at: string }; validation: InvoiceValidation; created_at: string }
export type Invoice = { invoice_id: string; merchant_id: string; original_filename: string; content_type: string; file_size: number; file_sha256: string; status: InvoiceStatus; uploaded_at: string; processed_at: string | null; confirmed_at: string | null; created_at: string; updated_at: string; extraction: InvoiceExtraction | null; extraction_history: InvoiceExtraction[]; extraction_attempts?: ExtractionAttempt[]; confirmed_data: InvoiceData | null; retention_category?: string; retention_reason?: string; retention_review_at?: string | null; legal_hold?: boolean; legal_hold_reason?: string | null; legal_hold_set_at?: string | null; deleted_at?: string | null; deletion_reason?: string | null }
export type InvoiceDeletionResult = { invoice_id: string; status: InvoiceStatus; deleted_at: string; storage_deleted: boolean; extractions_deleted: number; items_deleted: number; audit_logs_preserved: boolean; message: string }

export type EligibilityStatus = 'ELIGIBLE' | 'NOT_ELIGIBLE' | 'NEEDS_REVIEW'
export type EligibilityReason = { code: string; message: string }
export type PremiumTaxLine = { name: string; rate_bps: number; amount: string }
export type IndicativePremium = { currency: string; eligible_sum_insured: string; base_rate_bps: number; category_adjustment_bps: number; effective_rate_bps: number; base_premium_before_limits: string; minimum_premium: string; maximum_premium: string; limit_adjustment: string | null; base_premium: string; tax_breakdown: PremiumTaxLine[]; final_indicative_premium: string; calculation_version: string; explanation: string }
export type InsuranceProduct = { product_id: string; product_version_id: string; product_code: string; version: string; name: string; description: string; category: string; demo_status: string; coverage_description: string; covered_risks: string[]; exclusions: string[]; sum_insured_min: string; sum_insured_max: string; deductible: string; eligibility_configuration: Record<string, unknown>; premium_configuration: Record<string, unknown>; effective_from: string; effective_until: string | null; active: boolean; is_current: boolean }
export type RestockingSignal = { risk_event_id: string; payment_event_id: string; category: string; amount: string; currency: string; event_time: string; evaluated_at: string }
export type EligibilityRequest = { product_id: string; invoice_id: string; sum_insured: string; risk_event_id?: string | null }
export type EligibilityDecision = { decision_id: string; product_id: string; product_version: string; invoice_id: string; invoice_version: number; risk_event_id: string | null; status: EligibilityStatus; reasons: EligibilityReason[]; rule_version: string; calculation_version: string | null; sum_insured: string; premium: IndicativePremium | null; created_at: string }
export type QuotePreview = { quote_id: string; decision_id: string; product: Record<string, unknown>; invoice: Record<string, unknown>; eligibility: Record<string, unknown>; premium: IndicativePremium | null; rule_version: string; calculation_version: string | null; status: 'PREVIEWED' | 'SAVED' | 'DISMISSED'; expires_at: string; dismissed_at: string | null; created_at: string; updated_at: string }
export type SimulatedPolicyStatus = 'SIMULATION_REQUESTED' | 'SIMULATED_POLICY_CREATED' | 'SIMULATED_POLICY_ACTIVE' | 'SIMULATED_POLICY_EXPIRED' | 'SIMULATED_POLICY_CANCELLED' | 'SIMULATION_FAILED'
export type SimulatedPolicyEvent = { event_id: string; event_type: SimulatedPolicyStatus; details: Record<string, unknown>; demo_only: boolean; created_at: string }
export type SimulatedPolicy = { policy_id: string; quote_id: string; product_snapshot: Record<string, unknown>; quote_snapshot: Record<string, unknown>; simulated_reference_number: string; policy_status: SimulatedPolicyStatus; disclaimer_version: string; simulation: true; is_real_policy: false; coverage_is_active: false; confirmed_at: string; simulated_starts_at: string | null; simulated_expires_at: string | null; cancellation_reason: string | null; created_at: string; updated_at: string; events: SimulatedPolicyEvent[] }
export type SimulatedPolicyEventList = { policy_id: string; policy_status: SimulatedPolicyStatus; simulation: true; is_real_policy: false; coverage_is_active: false; events: SimulatedPolicyEvent[] }
export type SimulatedPolicyHistory = { policy_status: 'SIMULATED_POLICY_HISTORY'; simulation: true; is_real_policy: false; coverage_is_active: false; policies: SimulatedPolicy[] }

export interface AIStatus {
  mode: 'real' | 'simulated'
  provider: string
  model: string
  available: boolean
  status_label: 'READY' | 'CONFIGURED_UNVERIFIED' | 'SIMULATED_DEMO' | 'UNAVAILABLE'
  reason: string
  is_simulated: boolean
  last_success_at: string | null
  last_error_at: string | null
  last_error: string | null
  fallback_enabled?: boolean
  fallback_provider?: string | null
  fallback_model?: string | null
  fallback_available?: boolean
  fallback_reason?: string | null
}

export interface RestockingAIAnalysis {
  payment_event_id: string
  deterministic_decision: string
  rule_version: string
  pattern_summary: string
  reasoning: string
  uncertainty_notes: string[]
  missing_context: string[]
  ai_generated: boolean
  is_simulated: boolean
  provider: string
  model: string
}

export interface ProtectionAIExplanation {
  quote_id: string
  eligibility_status: string
  indicative_premium: string | null
  relevance_summary: string
  coverage_highlights: string[]
  key_exclusions: string[]
  ineligibility_reason: string | null
  missing_information: string[]
  disclaimer: string
  ai_generated: boolean
  is_simulated: boolean
  provider: string
  model: string
}

export type PortalRole = 'MERCHANT' | 'CONSUMER' | 'ADMIN'

export interface AuthMe {
  user_id: string
  email: string | null
  role: PortalRole
  has_merchant_profile: boolean
  has_consumer_profile: boolean
}

export interface AssistantCitation {
  doc_id: string
  title: string
  section: string
  version: string
  source_type: string
}

export interface AssistantAnswer {
  answer: string
  grounded_facts: string[]
  uncertainty_notes: string[]
  suggested_next_steps: string[]
  disclaimer: string
  ai_generated: boolean
  is_simulated: boolean
  provider: string
  model: string
  language?: string
  abstained?: boolean
  citations?: AssistantCitation[]
  untranslated_terms?: string[]
}

export interface ConsumerProfile {
  id: string
  auth_user_id: string
  full_name: string
  email: string | null
  phone: string | null
  city: string
  preferred_language: string
  status: string
}

export interface ConsumerConsent {
  id: string
  consent_type: 'education_personalization' | 'ai_assistant_processing' | 'product_discovery_updates'
  purpose: string
  status: 'granted' | 'revoked'
  consent_text_version: string
  granted_at: string
  revoked_at: string | null
}

export interface ConsumerCatalogueResponse {
  scope_notice: string
  illustrative_concepts: Array<{
    id: string
    code: string
    name: string
    description: string
    availability: string
  }>
}

export interface ConsumerHistoryResponse {
  demo_label: string
  items: Array<{
    id: string
    title: string
    summary: string
    status: string
  }>
}

export interface AdminOverview {
  metrics_note: string
  counts: {
    merchants: number
    synthetic_demo_merchants: number
    consumers: number
    invoices: number
    failed_invoices: number
    restocking_signals: number
    quotes: number
    simulated_policies: number
  }
  ai: {
    request_count: number
    success_count: number
    failure_count: number
    avg_latency_ms: number
    recent_errors: Array<{ timestamp: string; error: string }>
  }
}

export interface AdminMerchantRow {
  id: string
  business_name: string
  business_type: string
  city: string
  state: string
  status: string
  active_consents: number
  invoice_count: number
  created_at: string
}

export interface AdminConsumerRow {
  id: string
  city: string
  preferred_language: string
  status: string
  active_consents: number
  created_at: string
}

export interface AdminAIMonitoring {
  provider: string
  model: string
  mode: string
  available: boolean
  status_label: string
  reason: string
  last_success_at: string | null
  last_error_at: string | null
  last_error: string | null
  telemetry: AdminOverview['ai']
}

export interface AdminInvoiceRow {
  id: string
  merchant_id: string
  content_type: string
  file_size_bytes: number
  extraction_status: string
  confirmed: boolean
  failure_reason: string | null
  created_at: string
}

export interface AdminCatalogueRow {
  id: string
  code: string
  name: string
  description: string
  is_active: boolean
  version_count: number
  demo_only: boolean
}

export interface AdminQuoteRow {
  id: string
  merchant_id: string
  status: string
  rule_version: string
  calculation_version: string
  eligibility_status: string | null
  indicative_premium: string | null
  non_binding: boolean
  created_at: string
}

export interface AdminAuditRow {
  id: string
  source: string
  actor_auth_user_id: string
  action: string
  entity_type: string
  created_at: string
}

export interface AdminSettings {
  app_name: string
  app_env: string
  log_level: string
  ai_mode: string
  ai_provider: string
  ai_available: boolean
  invoice_storage_provider: string
  dev_auth_enabled: boolean
  api_rate_limit_per_minute: number
  auth_rate_limit_per_minute: number
  metrics_enabled: boolean
  secrets_exposed: boolean
}

export interface AdminAISummary {
  operational_summary: string
  key_observations: string[]
  recommended_checks: string[]
  disclaimer: string
  ai_generated: boolean
  is_simulated: boolean
  provider: string
  model: string
}

export interface InsuranceRecommendation {
  category: string
  title: string
  relevance_reason: string
  evidence: string[]
  risks_addressed: string[]
  key_exclusions: string[]
  missing_information: string[]
  catalogue_available: boolean
  matching_product_code: string | null
  matching_product_id: string | null
  matching_product_name: string | null
  catalogue_version: string | null
  quote_available: boolean
  data_freshness: string | null
  data_basis: string
  demo_only: boolean
  disclosures: string[]
}

export interface InsuranceInsights {
  merchant_business_type: string
  purchase_intelligence: {
    merchant_business_type: string
    confirmed_invoice_count: number
    unconfirmed_invoice_count: number
    total_confirmed_purchase_spend: string
    total_confirmed_tax: string
    suppliers: string[]
    detected_categories: string[]
    latest_confirmed_at: string | null
    data_basis: string
  }
  potential_risk_categories: string[]
  recommendations: InsuranceRecommendation[]
  catalogue_versions: string[]
  disclosures: string[]
}

export interface RiskAssessment {
  risk_category: string
  label: string
  exposure_status: 'EVIDENCE_AVAILABLE' | 'POTENTIAL_EXPOSURE' | 'INFORMATION_REQUIRED' | 'NOT_ENOUGH_INFORMATION'
  is_confirmed: boolean
  supporting_evidence: string[]
  evidence_source: string
  evidence_freshness: string | null
  missing_information: string[]
  questions_for_merchant: string[]
}

export interface RiskGraphNode {
  id: string
  stage: 'EVIDENCE' | 'ACTIVITY' | 'EXPOSURE' | 'CATEGORY' | 'PRODUCT'
  title: string
  summary: string
  evidence: string[]
}

export interface RiskGraphEdge {
  from_id: string
  to_id: string
  relation: string
}

export interface SurakshaIntelligence {
  context: {
    engine_name: string
    business_category: string
    purchase_intelligence: InsuranceInsights['purchase_intelligence']
    payment_activity_signals: {
      event_count: number
      total_simulated_amount: string
      latest_event_at: string | null
      source: string
      disclosure: string
    }
    restocking_signals: {
      signal_count: number
      latest_signal_at: string | null
      note: string
    }
    missing_information: string[]
  }
  risk_assessments: RiskAssessment[]
  risk_graph: {
    nodes: RiskGraphNode[]
    edges: RiskGraphEdge[]
  }
  recommendations: InsuranceRecommendation[]
  disclosures: string[]
}

export interface WhatIfResult {
  scenario_type: string
  title: string
  supported: boolean
  product_code?: string | null
  product_name?: string | null
  catalogue_version?: string | null
  hypothetical_loss?: string
  coverage_limit?: string
  deductible?: string | null
  illustrative_payable?: string | null
  applicable_exclusions?: string[]
  assumptions?: string[]
  limitation_reason: string
  disclosures: string[]
}

export interface AIEvaluationReport {
  evaluation_dataset: string
  evaluated_at: string
  total_cases: number
  passed_cases: number
  failed_cases: number
  pass_rate_measured: string
  metrics?: {
    schema_validation_pass_rate: string
    reconciliation_accuracy: string
    unsupported_claim_rate: string
    abstention_correctness: string
    latency_ms: number
    estimated_eval_cost_usd: number
    cost_note: string
  }
  cases: Array<{ case_id: string; category?: string; name: string; passed: boolean }>
  note: string
}

export interface MerchantFeedbackInput {
  feedback_type: 'discovery_survey' | 'recommendation_rating' | 'irrelevant_report'
  recommendation_category?: string
  usefulness_rating?: number
  is_relevant?: boolean
  operational_challenges?: string[]
  insurance_awareness?: string
  protection_concerns?: string
  comment?: string
}

export interface AdminFeedbackSummary {
  total_submissions: number
  discovery_surveys: number
  recommendation_ratings: number
  avg_usefulness_rating: number | null
  irrelevant_reports: number
  top_operational_challenges: Record<string, number>
  awareness_breakdown: Record<string, number>
  note: string
}
