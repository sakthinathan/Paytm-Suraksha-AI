from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user, resolve_user_role
from app.core.database import get_db
from app.models import AuditLog, Consent, Merchant, MerchantFeedback
from app.models.platform import UserRole
from app.schemas.merchant import MerchantCreate, MerchantRead, MerchantUpdate
from app.services.merchant_service import (
    MerchantProfileExistsError,
    create_profile,
    get_merchant_for_user,
    get_owned_merchant,
    update_profile,
)

router = APIRouter(tags=["merchants"])


def _profile_or_404(db: Session, user: AuthenticatedUser) -> Merchant:
    merchant = get_merchant_for_user(db, user.id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    return merchant


def _create_profile(db: Session, user: AuthenticatedUser, payload: MerchantCreate) -> Merchant:
    role = resolve_user_role(db, user)
    if role in {"CONSUMER", "ADMIN"}:
        raise HTTPException(status_code=403, detail="Only merchant accounts can create a merchant profile")
    try:
        merchant = create_profile(db, user, payload)
        if db.get(UserRole, user.id) is None:
            db.add(UserRole(auth_user_id=user.id, role="MERCHANT"))
            db.commit()
        return merchant
    except MerchantProfileExistsError as exc:
        raise HTTPException(
            status_code=409, detail="Profile already exists or unique field is in use"
        ) from exc


@router.post(
    "/api/v1/auth/profile", response_model=MerchantRead, status_code=status.HTTP_201_CREATED
)
def create_authenticated_profile(
    payload: MerchantCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MerchantRead:
    return _create_profile(db, user, payload)


# Backwards-compatible route name; it now has the same strict authenticated profile contract.
@router.post("/api/v1/merchants", response_model=MerchantRead, status_code=status.HTTP_201_CREATED)
def onboard_merchant(
    payload: MerchantCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MerchantRead:
    return _create_profile(db, user, payload)


@router.get("/api/v1/merchants/me", response_model=MerchantRead)
def read_my_profile(
    user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> MerchantRead:
    return _profile_or_404(db, user)


@router.patch("/api/v1/merchants/me", response_model=MerchantRead)
def patch_my_profile(
    payload: MerchantUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MerchantRead:
    merchant = _profile_or_404(db, user)
    try:
        return update_profile(db, merchant, payload)
    except MerchantProfileExistsError as exc:
        raise HTTPException(status_code=409, detail="Phone number is already in use") from exc


class MerchantFeedbackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback_type: str = Field(..., pattern="^(discovery_survey|recommendation_rating|irrelevant_report)$")
    recommendation_category: str | None = Field(default=None, max_length=64)
    usefulness_rating: int | None = Field(default=None, ge=1, le=5)
    is_relevant: bool | None = None
    operational_challenges: list[str] = Field(default_factory=list, max_length=10)
    insurance_awareness: str | None = Field(default=None, max_length=64)
    protection_concerns: str | None = Field(default=None, max_length=500)
    comment: str | None = Field(default=None, max_length=500)


@router.post("/api/v1/merchants/feedback", status_code=status.HTTP_201_CREATED)
def submit_merchant_feedback(
    payload: MerchantFeedbackCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    merchant = _profile_or_404(db, user)
    has_consent = db.scalar(
        select(Consent.id).where(Consent.merchant_id == merchant.id, Consent.status == "granted").limit(1)
    )
    if has_consent is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active merchant consent is required before submitting discovery or recommendation feedback.",
        )
    record = MerchantFeedback(
        merchant_id=merchant.id,
        feedback_type=payload.feedback_type,
        recommendation_category=payload.recommendation_category,
        usefulness_rating=payload.usefulness_rating,
        is_relevant=payload.is_relevant,
        operational_challenges=[c.strip()[:80] for c in payload.operational_challenges if c.strip()],
        insurance_awareness=payload.insurance_awareness,
        protection_concerns=payload.protection_concerns,
        comment=payload.comment,
        consent_verified=True,
    )
    db.add(record)
    db.flush()
    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor_auth_user_id=user.id,
            action="merchant.feedback_submitted",
            entity_type="merchant_feedback",
            entity_id=record.id,
            details={
                "feedback_type": payload.feedback_type,
                "recommendation_category": payload.recommendation_category,
                "is_relevant": payload.is_relevant,
                "usefulness_rating": payload.usefulness_rating,
            },
        )
    )
    db.commit()
    db.refresh(record)
    return record.to_summary_dict()


@router.get("/api/v1/merchants/feedback")
def list_my_feedback(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    merchant = _profile_or_404(db, user)
    rows = list(
        db.scalars(
            select(MerchantFeedback)
            .where(MerchantFeedback.merchant_id == merchant.id)
            .order_by(MerchantFeedback.created_at.desc())
            .limit(50)
        ).all()
    )
    return [row.to_summary_dict() for row in rows]


@router.get("/api/v1/merchants/{merchant_id}", response_model=MerchantRead, include_in_schema=False)
def read_merchant(
    merchant_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MerchantRead:
    merchant = get_owned_merchant(db, user.id, merchant_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant not found")
    return merchant
