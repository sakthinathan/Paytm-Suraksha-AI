from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, require_role
from app.core.database import get_db
from app.models.insurance import InsuranceProductVersion
from app.models.platform import ConsumerConsent, ConsumerProfile, PlatformAuditLog, UserRole

router = APIRouter(prefix="/api/v1/consumer", tags=["consumer"])

CONSUMER_CONSENT_PURPOSES = {
    "education_personalization": "Tailor protection education and glossary examples to your stated preferences.",
    "ai_assistant_processing": "Allow the Consumer AI Assistant to answer terminology and product education questions.",
    "product_discovery_updates": "Show illustrative Phase 2 protection concepts and non-binding demo explanations.",
}


class ConsumerProfileCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    city: str = Field(..., min_length=2, max_length=80)
    phone: str | None = Field(default=None, max_length=20)
    preferred_language: str = Field(default="en", max_length=32)


class ConsumerProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    city: str | None = Field(default=None, min_length=2, max_length=80)
    phone: str | None = Field(default=None, max_length=20)
    preferred_language: str | None = Field(default=None, max_length=32)


class ConsumerProfileRead(BaseModel):
    id: UUID
    auth_user_id: UUID
    full_name: str
    email: str | None = None
    phone: str | None = None
    city: str
    preferred_language: str
    status: str

    model_config = {"from_attributes": True}


class ConsumerConsentGrant(BaseModel):
    consent_type: str
    consent_text_version: str = Field(default="v1", max_length=32)


class ConsumerConsentRead(BaseModel):
    id: UUID
    consent_type: str
    purpose: str
    status: str
    consent_text_version: str
    granted_at: datetime
    revoked_at: datetime | None = None

    model_config = {"from_attributes": True}


@router.get("/me", response_model=ConsumerProfileRead)
def read_consumer_profile(
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
    db: Session = Depends(get_db),
) -> ConsumerProfile:
    profile = db.scalar(select(ConsumerProfile).where(ConsumerProfile.auth_user_id == user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Consumer profile not found")
    return profile


@router.post("/profile", response_model=ConsumerProfileRead, status_code=status.HTTP_201_CREATED)
def create_consumer_profile(
    payload: ConsumerProfileCreate,
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
    db: Session = Depends(get_db),
) -> ConsumerProfile:
    existing = db.scalar(select(ConsumerProfile).where(ConsumerProfile.auth_user_id == user.id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Consumer profile already exists")

    profile = ConsumerProfile(
        auth_user_id=user.id,
        full_name=payload.full_name.strip(),
        email=user.email,
        phone=payload.phone.strip() if payload.phone else None,
        city=payload.city.strip(),
        preferred_language=payload.preferred_language.strip() or "en",
    )
    db.add(profile)
    if db.get(UserRole, user.id) is None:
        db.add(UserRole(auth_user_id=user.id, role="CONSUMER"))
    db.flush()
    db.add(
        PlatformAuditLog(
            actor_auth_user_id=user.id,
            actor_role="CONSUMER",
            action="consumer.profile_created",
            entity_type="consumer_profile",
            entity_id=profile.id,
            details={"city": profile.city},
        )
    )
    db.commit()
    db.refresh(profile)
    return profile


@router.patch("/profile", response_model=ConsumerProfileRead)
def update_consumer_profile(
    payload: ConsumerProfileUpdate,
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
    db: Session = Depends(get_db),
) -> ConsumerProfile:
    profile = db.scalar(select(ConsumerProfile).where(ConsumerProfile.auth_user_id == user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Consumer profile not found")

    if payload.full_name is not None:
        profile.full_name = payload.full_name.strip()
    if payload.city is not None:
        profile.city = payload.city.strip()
    if payload.phone is not None:
        profile.phone = payload.phone.strip() or None
    if payload.preferred_language is not None:
        profile.preferred_language = payload.preferred_language.strip() or "en"
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/consents", response_model=list[ConsumerConsentRead])
def list_consumer_consents(
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
    db: Session = Depends(get_db),
) -> list[ConsumerConsent]:
    profile = db.scalar(select(ConsumerProfile).where(ConsumerProfile.auth_user_id == user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Consumer profile not found")
    return list(
        db.scalars(
            select(ConsumerConsent)
            .where(ConsumerConsent.consumer_id == profile.id)
            .order_by(ConsumerConsent.created_at.desc())
        )
    )


@router.post("/consents", response_model=ConsumerConsentRead, status_code=status.HTTP_201_CREATED)
def grant_consumer_consent(
    payload: ConsumerConsentGrant,
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
    db: Session = Depends(get_db),
) -> ConsumerConsent:
    profile = db.scalar(select(ConsumerProfile).where(ConsumerProfile.auth_user_id == user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Consumer profile not found")
    if payload.consent_type not in CONSUMER_CONSENT_PURPOSES:
        raise HTTPException(status_code=422, detail="Unsupported consumer consent type")

    active = db.scalar(
        select(ConsumerConsent).where(
            ConsumerConsent.consumer_id == profile.id,
            ConsumerConsent.consent_type == payload.consent_type,
            ConsumerConsent.status == "granted",
        )
    )
    if active is not None:
        raise HTTPException(status_code=409, detail="This consent is already active")

    consent = ConsumerConsent(
        consumer_id=profile.id,
        consent_type=payload.consent_type,
        purpose=CONSUMER_CONSENT_PURPOSES[payload.consent_type],
        status="granted",
        consent_text_version=payload.consent_text_version,
        granted_at=datetime.now(UTC),
    )
    db.add(consent)
    db.flush()
    db.add(
        PlatformAuditLog(
            actor_auth_user_id=user.id,
            actor_role="CONSUMER",
            action="consumer.consent_granted",
            entity_type="consumer_consent",
            entity_id=consent.id,
            details={"consent_type": consent.consent_type},
        )
    )
    db.commit()
    db.refresh(consent)
    return consent


@router.post("/consents/{consent_id}/revoke", response_model=ConsumerConsentRead)
def revoke_consumer_consent(
    consent_id: UUID,
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
    db: Session = Depends(get_db),
) -> ConsumerConsent:
    profile = db.scalar(select(ConsumerProfile).where(ConsumerProfile.auth_user_id == user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Consumer profile not found")
    consent = db.scalar(
        select(ConsumerConsent).where(
            ConsumerConsent.id == consent_id,
            ConsumerConsent.consumer_id == profile.id,
            ConsumerConsent.status == "granted",
        )
    )
    if consent is None:
        raise HTTPException(status_code=404, detail="Active consent not found")
    consent.status = "revoked"
    consent.revoked_at = datetime.now(UTC)
    db.add(
        PlatformAuditLog(
            actor_auth_user_id=user.id,
            actor_role="CONSUMER",
            action="consumer.consent_revoked",
            entity_type="consumer_consent",
            entity_id=consent.id,
            details={"consent_type": consent.consent_type},
        )
    )
    db.commit()
    db.refresh(consent)
    return consent


@router.get("/catalogue")
def consumer_catalogue_discovery(
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    del user
    products = list(
        db.scalars(
            select(InsuranceProductVersion).where(InsuranceProductVersion.active.is_(True))
        )
    )
    return {
        "scope_notice": (
            "PHASE 2 PLACEHOLDER · DEMO ONLY: The current suraksh(AI) MVP demonstrates Merchant Stock and "
            "Goods-in-Transit concepts. Personal, health, life, or accident consumer insurance products "
            "are not offered and require licensed insurer partnerships and regulatory compliance."
        ),
        "illustrative_concepts": [
            {
                "id": str(p.id),
                "code": p.category,
                "name": p.name,
                "description": p.description,
                "availability": "MVP Merchant Illustrative Concept (Non-Binding)",
            }
            for p in products
        ],
    }


@router.get("/history")
def consumer_simulated_history(
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
) -> dict[str, object]:
    del user
    return {
        "demo_label": "DEMO / SIMULATED / NO REAL COVERAGE",
        "items": [
            {
                "id": "sim-edu-01",
                "title": "Protection Terminology Walkthrough",
                "summary": "Explored Sum Insured, Exclusions, and Indicative Quote concepts.",
                "status": "SIMULATED_EXAMPLE",
            },
            {
                "id": "sim-edu-02",
                "title": "Consent & Privacy Governance Preview",
                "summary": "Reviewed explicit opt-in and revocation controls.",
                "status": "SIMULATED_EXAMPLE",
            },
        ],
    }
