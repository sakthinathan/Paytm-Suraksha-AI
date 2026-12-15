from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.models import Merchant
from app.schemas.merchant import MerchantCreate, MerchantUpdate


class MerchantProfileExistsError(Exception):
    pass


def create_profile(db: Session, user: AuthenticatedUser, payload: MerchantCreate) -> Merchant:
    merchant = Merchant(
        auth_user_id=user.id,
        owner_name=payload.owner_name,
        display_name=payload.owner_name,
        business_name=payload.business_name,
        business_type=payload.business_type,
        phone=payload.phone,
        email=str(payload.email) if payload.email else user.email,
        preferred_language=payload.preferred_language,
        city=payload.city,
        state=payload.state,
    )
    db.add(merchant)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise MerchantProfileExistsError from exc
    db.refresh(merchant)
    return merchant


def get_merchant_for_user(db: Session, user_id: UUID) -> Merchant | None:
    return db.scalar(select(Merchant).where(Merchant.auth_user_id == user_id))


def get_owned_merchant(db: Session, user_id: UUID, merchant_id: UUID) -> Merchant | None:
    return db.scalar(
        select(Merchant).where(Merchant.auth_user_id == user_id, Merchant.id == merchant_id)
    )


def update_profile(db: Session, merchant: Merchant, payload: MerchantUpdate) -> Merchant:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(merchant, field, str(value) if field == "email" and value else value)
    merchant.display_name = merchant.owner_name
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise MerchantProfileExistsError from exc
    db.refresh(merchant)
    return merchant


def lock_merchant_for_user(db: Session, user_id: UUID) -> Merchant | None:
    """Serialize merchant-scoped writes across event evaluation and consent changes."""
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
        statement = select(Merchant).where(Merchant.auth_user_id == user_id)
    else:
        statement = select(Merchant).where(Merchant.auth_user_id == user_id).with_for_update()
    return db.scalar(statement)
