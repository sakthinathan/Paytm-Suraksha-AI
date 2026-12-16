import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EligibilityStatus(StrEnum):
    ELIGIBLE = "ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class QuoteStatus(StrEnum):
    PREVIEWED = "PREVIEWED"
    SAVED = "SAVED"
    DISMISSED = "DISMISSED"


class InsuranceProductRead(BaseModel):
    product_id: uuid.UUID
    product_version_id: uuid.UUID
    product_code: str
    version: str
    name: str
    description: str
    category: str
    demo_status: str
    coverage_description: str
    covered_risks: list[str]
    exclusions: list[str]
    sum_insured_min: Decimal
    sum_insured_max: Decimal
    deductible: Decimal
    eligibility_configuration: dict
    premium_configuration: dict
    effective_from: datetime
    effective_until: datetime | None
    active: bool
    is_current: bool


class RestockingSignalRead(BaseModel):
    risk_event_id: uuid.UUID
    payment_event_id: uuid.UUID
    category: str
    amount: Decimal
    currency: str
    event_time: datetime
    evaluated_at: datetime


class EligibilityEvaluateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    invoice_id: uuid.UUID
    sum_insured: Decimal
    risk_event_id: uuid.UUID | None = None

    @field_validator("sum_insured")
    @classmethod
    def validate_sum_insured(cls, value: Decimal) -> Decimal:
        if not value.is_finite():
            raise ValueError("sum_insured must be a finite amount")
        if value.as_tuple().exponent < -2:
            raise ValueError("sum_insured supports at most two decimal places")
        return value


class EligibilityReason(BaseModel):
    code: str
    message: str


class PremiumTaxLine(BaseModel):
    name: str
    rate_bps: int
    amount: Decimal


class IndicativePremium(BaseModel):
    currency: str
    eligible_sum_insured: Decimal
    base_rate_bps: int
    category_adjustment_bps: int
    effective_rate_bps: int
    base_premium_before_limits: Decimal
    minimum_premium: Decimal
    maximum_premium: Decimal
    limit_adjustment: str | None
    base_premium: Decimal
    tax_breakdown: list[PremiumTaxLine]
    final_indicative_premium: Decimal
    calculation_version: str
    explanation: str


class EligibilityDecisionRead(BaseModel):
    decision_id: uuid.UUID
    product_id: uuid.UUID
    product_version: str
    invoice_id: uuid.UUID
    invoice_version: int
    risk_event_id: uuid.UUID | None
    status: EligibilityStatus
    reasons: list[EligibilityReason]
    rule_version: str
    calculation_version: str | None
    sum_insured: Decimal
    premium: IndicativePremium | None
    created_at: datetime


class QuotePreviewRead(BaseModel):
    quote_id: uuid.UUID
    decision_id: uuid.UUID
    product: dict
    invoice: dict
    eligibility: dict
    premium: IndicativePremium | None
    rule_version: str
    calculation_version: str | None
    status: QuoteStatus
    expires_at: datetime
    dismissed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class QuoteDismissInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=240)
