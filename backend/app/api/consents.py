from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_db
from app.models import Merchant
from app.schemas.consent import ConsentCurrent, ConsentGrant, ConsentRead
from app.services.consent_service import (
    ConsentAlreadyGrantedError,
    ConsentRevocationError,
    consent_history,
    current_consents,
    grant_consent,
    revoke_consent,
)
from app.services.merchant_service import lock_merchant_for_user

router = APIRouter(prefix="/api/v1/consents", tags=["consents"])


def _owned_profile(db: Session, user: AuthenticatedUser) -> Merchant:
    merchant = db.scalar(select(Merchant).where(Merchant.auth_user_id == user.id))
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    return merchant


@router.post("", response_model=ConsentRead, status_code=status.HTTP_201_CREATED)
def grant(
    payload: ConsentGrant,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentRead:
    merchant = lock_merchant_for_user(db, user.id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    try:
        return grant_consent(db, user, merchant, payload.consent_type, payload.consent_text_version)
    except ConsentAlreadyGrantedError as exc:
        raise HTTPException(status_code=409, detail="This consent is already active") from exc


@router.get("/me", response_model=list[ConsentCurrent])
def current(
    user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ConsentCurrent]:
    return current_consents(db, _owned_profile(db, user))


@router.get("/history", response_model=list[ConsentRead])
def history(
    user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ConsentRead]:
    return consent_history(db, _owned_profile(db, user))


@router.post("/{consent_id}/revoke", response_model=ConsentRead)
def revoke(
    consent_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentRead:
    merchant = lock_merchant_for_user(db, user.id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    try:
        return revoke_consent(db, user, merchant, consent_id)
    except ConsentRevocationError as exc:
        raise HTTPException(status_code=404, detail="Active consent not found") from exc
