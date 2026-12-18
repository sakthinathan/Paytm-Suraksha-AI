from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user, resolve_user_role
from app.core.database import get_db
from app.models import Merchant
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
