from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.merchant import MerchantCreate, MerchantRead
from app.services.merchant_service import DuplicateMerchantError, create_merchant, get_merchant

router = APIRouter(prefix="/api/v1/merchants", tags=["merchants"])


@router.post("", response_model=MerchantRead, status_code=status.HTTP_201_CREATED)
def onboard_merchant(payload: MerchantCreate, db: Session = Depends(get_db)) -> MerchantRead:  # noqa: B008
    try:
        return create_merchant(db, payload)
    except DuplicateMerchantError as exc:
        raise HTTPException(status_code=409, detail="A merchant with this phone already exists") from exc


@router.get("/{merchant_id}", response_model=MerchantRead)
def read_merchant(merchant_id: UUID, db: Session = Depends(get_db)) -> MerchantRead:  # noqa: B008
    merchant = get_merchant(db, merchant_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant not found")
    return merchant
