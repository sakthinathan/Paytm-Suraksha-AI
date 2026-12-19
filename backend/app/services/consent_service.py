import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.models import AuditLog, Consent, Merchant
from app.schemas.consent import (
    CONSENT_PROVIDER_SCOPE,
    CONSENT_PURPOSES,
    LATEST_CONSENT_VERSIONS,
    ConsentType,
    is_multi_provider_consent_version,
)


class ConsentAlreadyGrantedError(Exception):
    pass


class ConsentRevocationError(Exception):
    pass


class ConsentRequiredError(Exception):
    pass


def _write_audit(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    action: str,
    consent: Consent,
    extra_details: dict[str, object] | None = None,
) -> None:
    details: dict[str, object] = {
        "consent_type": consent.consent_type,
        "status": consent.status,
        "consent_text_version": consent.consent_text_version,
    }
    if extra_details:
        details.update(extra_details)
    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor_auth_user_id=user.id,
            action=action,
            entity_type="consent",
            entity_id=consent.id,
            details=details,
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
    now = datetime.now(UTC)
    superseded: Consent | None = None
    if latest and latest.status == "granted":
        can_upgrade = (
            consent_type == ConsentType.INVOICE_PROCESSING
            and not is_multi_provider_consent_version(latest.consent_text_version)
            and is_multi_provider_consent_version(text_version)
        )
        if not can_upgrade:
            raise ConsentAlreadyGrantedError
        # Preserve the historical v1 row intact (same version, purpose, granted_at);
        # mark it superseded/revoked so the partial unique index allows the new v2-multi-ai grant.
        latest.status = "revoked"
        latest.revoked_at = now
        superseded = latest
        _write_audit(
            db,
            user,
            merchant,
            "consent.superseded",
            latest,
            {
                "superseded_by_version": text_version,
                "reason": "explicit_multi_provider_upgrade",
            },
        )
        db.flush()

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
    extra_audit: dict[str, object] = {}
    if consent_type == ConsentType.INVOICE_PROCESSING:
        extra_audit["provider_scope"] = (
            CONSENT_PROVIDER_SCOPE[ConsentType.INVOICE_PROCESSING]
            if is_multi_provider_consent_version(text_version)
            else ["OpenAI"]
        )
    if superseded is not None:
        extra_audit["supersedes_consent_id"] = str(superseded.id)
        extra_audit["supersedes_version"] = superseded.consent_text_version
    _write_audit(db, user, merchant, "consent.granted", record, extra_audit)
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
    results: list[dict[str, object]] = []
    for kind, purpose in CONSENT_PURPOSES.items():
        record = latest_by_type.get(kind.value)
        status = record.status if record is not None else "not_granted"
        current_version = record.consent_text_version if record is not None else None
        latest_version = LATEST_CONSENT_VERSIONS[kind]
        is_invoice = kind == ConsentType.INVOICE_PROCESSING
        multi_ok = bool(
            is_invoice and status == "granted" and is_multi_provider_consent_version(current_version)
        )
        upgrade_required = bool(
            is_invoice and status == "granted" and not is_multi_provider_consent_version(current_version)
        )
        if is_invoice:
            scope = (
                CONSENT_PROVIDER_SCOPE[ConsentType.INVOICE_PROCESSING]
                if multi_ok
                else (["OpenAI"] if status == "granted" else [])
            )
            display_purpose = record.purpose if (upgrade_required and record is not None) else purpose
        else:
            scope = []
            display_purpose = purpose
        results.append(
            {
                "consent_type": kind.value,
                "purpose": display_purpose,
                "status": status,
                "current_record": record,
                "current_version": current_version,
                "latest_version": latest_version,
                "latest_disclosure": purpose if is_invoice else None,
                "upgrade_required": upgrade_required,
                "multi_provider_authorized": multi_ok,
                "provider_scope": scope,
            }
        )
    return results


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
