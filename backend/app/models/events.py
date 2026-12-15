import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('supplier_payment', 'customer_payment', 'refund', "
            "'cash_withdrawal', 'utility_payment', 'other')",
            name="ck_payment_events_type",
        ),
        CheckConstraint("amount > 0", name="ck_payment_events_amount_positive"),
        CheckConstraint("currency = 'INR'", name="ck_payment_events_currency_inr"),
        CheckConstraint("source = 'SIMULATOR'", name="ck_payment_events_source_simulator"),
        Index("ix_payment_events_merchant_time", "merchant_id", "event_time"),
        Index("ix_payment_events_merchant_type_time", "merchant_id", "event_type", "event_time"),
        Index("ix_payment_events_merchant_fingerprint", "merchant_id", "event_fingerprint"),
        Index("uq_payment_events_idempotency", "merchant_id", "idempotency_key", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    category: Mapped[str | None] = mapped_column(String(48), nullable=True)
    merchant_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATOR")
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    event_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class EventRuleVersion(Base):
    __tablename__ = "event_rule_versions"
    __table_args__ = (
        Index("uq_event_rule_versions_rule_version", "rule_version", unique=True),
        Index(
            "uq_event_rule_versions_one_active",
            "active",
            unique=True,
            postgresql_where=text("active = true"),
            sqlite_where=text("active = 1"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rule_version: Mapped[str] = mapped_column(String(40), nullable=False)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RiskEvent(Base):
    __tablename__ = "risk_events"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('POTENTIAL_RESTOCKING', 'NOT_ELIGIBLE', 'SUPPRESSED', 'CONSENT_REQUIRED')",
            name="ck_risk_events_decision",
        ),
        Index("uq_risk_events_event_rule", "payment_event_id", "rule_version", unique=True),
        Index(
            "uq_risk_events_one_potential_per_payment",
            "payment_event_id",
            unique=True,
            postgresql_where=text("decision = 'POTENTIAL_RESTOCKING'"),
            sqlite_where=text("decision = 'POTENTIAL_RESTOCKING'"),
        ),
        Index("ix_risk_events_merchant_evaluated", "merchant_id", "evaluated_at"),
        Index("ix_risk_events_merchant_decision", "merchant_id", "decision", "evaluated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    payment_event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payment_events.id", ondelete="CASCADE"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reason_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    suppression_reason: Mapped[str | None] = mapped_column(String(240), nullable=True)
    rule_version: Mapped[str] = mapped_column(String(40), nullable=False)
    rule_configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class EventSuppression(Base):
    __tablename__ = "event_suppressions"
    __table_args__ = (
        Index(
            "uq_event_suppressions_event_rule_reason",
            "payment_event_id",
            "rule_version",
            "reason_code",
            unique=True,
        ),
        Index("ix_event_suppressions_merchant_created", "merchant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    payment_event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payment_events.id", ondelete="CASCADE"), nullable=False
    )
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
