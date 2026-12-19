import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ConsentType(StrEnum):
    PAYMENT_EVENT_PROCESSING = "payment_event_processing"
    RESTOCKING_DETECTION = "restocking_detection"
    INVOICE_PROCESSING = "invoice_processing"
    INSURANCE_OFFER_NOTIFICATIONS = "insurance_offer_notifications"


INVOICE_PROCESSING_MULTI_PROVIDER_CONSENT_VERSION = "v2-multi-ai"


def is_multi_provider_consent_version(version: str | None) -> bool:
    """Return True if the recorded consent version explicitly discloses multi-provider AI."""
    if not version:
        return False
    normalized = version.strip().lower()
    return normalized == INVOICE_PROCESSING_MULTI_PROVIDER_CONSENT_VERSION or normalized.startswith(
        "v2"
    )


CONSENT_PURPOSES = {
    ConsentType.PAYMENT_EVENT_PROCESSING: "Process simulated payment event data to support the merchant journey.",
    ConsentType.RESTOCKING_DETECTION: "Detect potential restocking opportunities from authorised simulated events.",
    ConsentType.INVOICE_PROCESSING: (
        "Process invoices you choose to upload using configured external AI extraction providers "
        "(OpenAI primary, optional Google Gemini fallback) to extract purchase details for your review."
    ),
    ConsentType.INSURANCE_OFFER_NOTIFICATIONS: "Notify you when a relevant demo insurance offer is available for review.",
}


class ConsentGrant(BaseModel):
    consent_type: ConsentType
    consent_text_version: str = Field(min_length=1, max_length=32)


class ConsentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    merchant_id: uuid.UUID
    consent_type: ConsentType
    purpose: str
    status: str
    consent_text_version: str
    granted_at: datetime
    revoked_at: datetime | None
    created_at: datetime


CONSENT_PROVIDER_SCOPE: dict[ConsentType, list[str]] = {
    ConsentType.INVOICE_PROCESSING: ["OpenAI", "Google Gemini"],
}

LATEST_CONSENT_VERSIONS: dict[ConsentType, str] = {
    ConsentType.PAYMENT_EVENT_PROCESSING: "v1",
    ConsentType.RESTOCKING_DETECTION: "v1",
    ConsentType.INVOICE_PROCESSING: INVOICE_PROCESSING_MULTI_PROVIDER_CONSENT_VERSION,
    ConsentType.INSURANCE_OFFER_NOTIFICATIONS: "v1",
}


class ConsentCurrent(BaseModel):
    consent_type: ConsentType
    purpose: str
    status: str
    current_record: ConsentRead | None
    current_version: str | None = None
    latest_version: str = "v1"
    latest_disclosure: str | None = None
    upgrade_required: bool = False
    multi_provider_authorized: bool = False
    provider_scope: list[str] = Field(default_factory=list)
