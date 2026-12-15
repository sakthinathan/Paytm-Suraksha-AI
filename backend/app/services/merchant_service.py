from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Merchant
from app.schemas.merchant import MerchantCreate


class DuplicateMerchantError(Exception):
    pass


def create_merchant(db: Session, payload: MerchantCreate) -> Merchant:
    merchant = Merchant(**payload.model_dump())
    db.add(merchant)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateMerchantError from exc
    db.refresh(merchant)
    return merchant


def get_merchant(db: Session, merchant_id: UUID) -> Merchant | None:
    return db.scalar(select(Merchant).where(Merchant.id == merchant_id))
