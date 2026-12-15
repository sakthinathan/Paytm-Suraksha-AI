import uuid
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


class PaymentEventType(StrEnum):
    SUPPLIER_PAYMENT = "supplier_payment"
    CUSTOMER_PAYMENT = "customer_payment"
    REFUND = "refund"
    CASH_WITHDRAWAL = "cash_withdrawal"
    UTILITY_PAYMENT = "utility_payment"
    OTHER = "other"


class PaymentEventCategory(StrEnum):
    INVENTORY_RESTOCK = "inventory_restock"
    INVENTORY_PURCHASE = "inventory_purchase"
    OTHER = "other"


class EventSimulationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: PaymentEventType
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: Literal["INR"] = "INR"
    category: PaymentEventCategory | None = None
    merchant_reference: str | None = Field(default=None, max_length=120)
    event_time: datetime
    description: str | None = Field(default=None, max_length=500)

    @field_validator("event_time")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("event_time must include a timezone")
        return value.astimezone(UTC)

    @field_validator("merchant_reference", "description")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class PaymentEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: uuid.UUID = Field(validation_alias=AliasChoices("id", "event_id"))
    merchant_id: uuid.UUID
    event_type: PaymentEventType
    amount: Decimal
    currency: str
    category: PaymentEventCategory | None
    merchant_reference: str | None
    event_time: datetime
    source: str
    description: str | None
    idempotency_key: str
    created_at: datetime

    @field_validator("event_time", "created_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class EventDecision(StrEnum):
    POTENTIAL_RESTOCKING = "POTENTIAL_RESTOCKING"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    SUPPRESSED = "SUPPRESSED"
    CONSENT_REQUIRED = "CONSENT_REQUIRED"


class RiskEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    risk_event_id: uuid.UUID = Field(validation_alias=AliasChoices("id", "risk_event_id"))
    merchant_id: uuid.UUID
    payment_event_id: uuid.UUID
    decision: EventDecision
    eligible: bool
    reason_codes: list[str]
    suppression_reason: str | None
    rule_version: str
    rule_configuration: dict[str, Any]
    evaluated_at: datetime
    created_at: datetime

    @field_validator("evaluated_at", "created_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class PaymentEventDetail(PaymentEventRead):
    latest_evaluation: RiskEventRead | None = None


class EventSummary(BaseModel):
    total_events: int
    potential_opportunities: int
    not_eligible: int
    suppressed: int
    consent_blocked_attempts: int


class ConsentBlockedDetail(BaseModel):
    decision: Literal["CONSENT_REQUIRED"] = "CONSENT_REQUIRED"
    eligible: Literal[False] = False
    reason_codes: list[str]
    suppression_reason: str
    required_consents: list[str]
