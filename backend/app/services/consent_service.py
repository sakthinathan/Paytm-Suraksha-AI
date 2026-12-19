import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.models import AuditLog, Consent, Merchant
from app.schemas.consent import CONSENT_PURPOSES, ConsentType


class ConsentAlreadyGrantedError(Exception):
    pass


class ConsentRevocationError(Exception):
    pass


class ConsentRequiredError(Exception):
    pass


def _write_audit(
    db: Session, user: AuthenticatedUser, merchant: Merchant, action: str, consent: Consent
) -> None:
    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor_auth_user_id=user.id,
            action=action,
            entity_type="consent",
            entity_id=consent.id,
            details={"consent_type": consent.consent_type, "status": consent.status},
        )
    )


def grant_consent(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    consent_type: ConsentType,
    text_version: str,
) -> Consent:
    latest = db.scalar(
        select(Consent)
        .where(Consent.merchant_id == merchant.id, Consent.consent_type == consent_type.value)
        .order_by(Consent.created_at.desc(), Consent.id.desc())
        .limit(1)
    )
    if latest and latest.status == "granted":
        raise ConsentAlreadyGrantedError

    now = datetime.now(UTC)
    record = Consent(
        merchant_id=merchant.id,
        consent_type=consent_type.value,
        purpose=CONSENT_PURPOSES[consent_type],
        status="granted",
        consent_text_version=text_version,
        granted_at=now,
        created_at=now,
    )
    db.add(record)
    db.flush()
    _write_audit(db, user, merchant, "consent.granted", record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConsentAlreadyGrantedError from exc
    db.refresh(record)
    return record


def revoke_consent(
    db: Session, user: AuthenticatedUser, merchant: Merchant, consent_id: uuid.UUID
) -> Consent:
    record = db.scalar(
        select(Consent).where(Consent.id == consent_id, Consent.merchant_id == merchant.id)
    )
    if record is None or record.status != "granted":
        raise ConsentRevocationError
    record.status = "revoked"
    record.revoked_at = datetime.now(UTC)
    _write_audit(db, user, merchant, "consent.revoked", record)
    db.commit()
    db.refresh(record)
    return record


def current_consents(db: Session, merchant: Merchant) -> list[dict[str, object]]:
    latest_by_type: dict[str, Consent] = {}
    rows = db.scalars(
        select(Consent)
        .where(Consent.merchant_id == merchant.id)
        .order_by(Consent.created_at.desc(), Consent.id.desc())
    ).all()
    for row in rows:
        latest_by_type.setdefault(row.consent_type, row)
    return [
        {
            "consent_type": kind.value,
            "purpose": purpose,
            "status": latest_by_type[kind.value].status
            if kind.value in latest_by_type
            else "not_granted",
            "current_record": latest_by_type.get(kind.value),
        }
        for kind, purpose in CONSENT_PURPOSES.items()
    ]


def consent_history(db: Session, merchant: Merchant) -> list[Consent]:
    return list(
        db.scalars(
            select(Consent)
            .where(Consent.merchant_id == merchant.id)
            .order_by(Consent.created_at.desc(), Consent.id.desc())
        ).all()
    )


def get_active_consent(db: Session, merchant: Merchant, consent_type: ConsentType) -> Consent:
    latest = db.scalar(
        select(Consent)
        .where(Consent.merchant_id == merchant.id, Consent.consent_type == consent_type.value)
        .order_by(Consent.created_at.desc(), Consent.id.desc())
        .limit(1)
    )
    if latest is None or latest.status != "granted":
        raise ConsentRequiredError(f"Active {consent_type.value} consent is required")
    return latest


def assert_active_consent(db: Session, merchant: Merchant, consent_type: ConsentType) -> None:
    get_active_consent(db, merchant, consent_type)
