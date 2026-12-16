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
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class InsuranceProduct(Base):
    __tablename__ = "insurance_products"
    __table_args__ = (Index("uq_insurance_products_code", "product_code", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_code: Mapped[str] = mapped_column(String(48), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class InsuranceProductVersion(Base):
    __tablename__ = "insurance_product_versions"
    __table_args__ = (
        UniqueConstraint("product_id", "version", name="uq_insurance_product_versions"),
        CheckConstraint("sum_insured_min > 0", name="ck_insurance_sum_min_positive"),
        CheckConstraint("sum_insured_max >= sum_insured_min", name="ck_insurance_sum_limits"),
        CheckConstraint("deductible >= 0", name="ck_insurance_deductible_nonnegative"),
        Index("ix_insurance_product_versions_product_active", "product_id", "active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("insurance_products.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    demo_status: Mapped[str] = mapped_column(String(24), nullable=False, default="ILLUSTRATIVE")
    coverage_description: Mapped[str] = mapped_column(String(1000), nullable=False)
    covered_risks: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    exclusions: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    sum_insured_min: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    sum_insured_max: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    deductible: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    eligibility_configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    premium_configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class EligibilityRuleVersion(Base):
    __tablename__ = "eligibility_rule_versions"
    __table_args__ = (
        UniqueConstraint("product_version_id", "rule_version", name="uq_eligibility_rule_version"),
        Index("ix_eligibility_rules_active", "product_version_id", "active"),
        Index(
            "uq_eligibility_rules_one_active",
            "product_version_id",
            unique=True,
            postgresql_where=text("active = true"),
            sqlite_where=text("active = 1"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("insurance_product_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    rule_version: Mapped[str] = mapped_column(String(40), nullable=False)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class QuoteDecision(Base):
    __tablename__ = "quote_decisions"
    __table_args__ = (
        UniqueConstraint("merchant_id", "idempotency_key", name="uq_quote_decision_idempotency"),
        Index("ix_quote_decisions_merchant_created", "merchant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("insurance_products.id"), nullable=False
    )
    product_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("insurance_product_versions.id"), nullable=False
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id"), nullable=False
    )
    invoice_extraction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoice_extractions.id"), nullable=True
    )
    risk_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("risk_events.id"), nullable=True
    )
    eligibility_status: Mapped[str] = mapped_column(String(24), nullable=False)
    reason_codes: Mapped[list[dict[str, str]]] = mapped_column(JSON, nullable=False)
    eligibility_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    rule_version: Mapped[str] = mapped_column(String(40), nullable=False)
    calculation_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    requested_sum_insured: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    premium_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class QuotePreview(Base):
    __tablename__ = "quote_previews"
    __table_args__ = (
        UniqueConstraint("merchant_id", "idempotency_key", name="uq_quote_preview_idempotency"),
        Index("ix_quote_previews_merchant_created", "merchant_id", "created_at"),
        CheckConstraint(
            "status IN ('PREVIEWED', 'SAVED', 'DISMISSED')", name="ck_quote_preview_status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    decision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quote_decisions.id", ondelete="RESTRICT"), nullable=False
    )
    product_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    invoice_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    eligibility_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    premium_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    rule_version: Mapped[str] = mapped_column(String(40), nullable=False)
    calculation_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PREVIEWED")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class SimulationConfirmation(Base):
    __tablename__ = "simulation_confirmations"
    __table_args__ = (
        UniqueConstraint("merchant_id", "idempotency_key", name="uq_sim_confirm_idempotency"),
        UniqueConstraint("quote_id", name="uq_sim_confirm_quote"),
        CheckConstraint("demo_only = true", name="ck_sim_confirmation_demo_only"),
        Index("ix_sim_confirmations_merchant_created", "merchant_id", "confirmed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    quote_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quote_previews.id", ondelete="RESTRICT"), nullable=False
    )
    product_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("insurance_product_versions.id"), nullable=False
    )
    confirmation_action: Mapped[str] = mapped_column(String(48), nullable=False)
    disclaimer_version: Mapped[str] = mapped_column(String(40), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    demo_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SimulatedPolicy(Base):
    __tablename__ = "simulated_policies"
    __table_args__ = (
        UniqueConstraint("quote_id", name="uq_sim_policy_quote"),
        UniqueConstraint("merchant_id", "idempotency_key", name="uq_sim_policy_idempotency"),
        UniqueConstraint("simulated_reference_number", name="uq_sim_policy_reference"),
        CheckConstraint(
            "policy_status IN ('SIMULATION_REQUESTED', 'SIMULATED_POLICY_CREATED', "
            "'SIMULATED_POLICY_ACTIVE', 'SIMULATED_POLICY_EXPIRED', "
            "'SIMULATED_POLICY_CANCELLED', 'SIMULATION_FAILED')",
            name="ck_simulated_policy_status",
        ),
        CheckConstraint("is_real_policy = false", name="ck_sim_policy_not_real"),
        CheckConstraint("coverage_is_active = false", name="ck_sim_policy_no_coverage"),
        Index("ix_sim_policies_merchant_created", "merchant_id", "created_at"),
        Index("ix_sim_policies_merchant_status", "merchant_id", "policy_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    quote_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quote_previews.id", ondelete="RESTRICT"), nullable=False
    )
    confirmation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulation_confirmations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("insurance_products.id"), nullable=False
    )
    product_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("insurance_product_versions.id"), nullable=False
    )
    product_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    quote_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    simulated_reference_number: Mapped[str] = mapped_column(String(48), nullable=False)
    policy_status: Mapped[str] = mapped_column(String(40), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    disclaimer_version: Mapped[str] = mapped_column(String(40), nullable=False)
    is_real_policy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    coverage_is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    simulated_starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    simulated_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class SimulatedPolicyEvent(Base):
    __tablename__ = "simulated_policy_events"
    __table_args__ = (
        Index("ix_sim_policy_events_policy_created", "policy_id", "created_at"),
        UniqueConstraint("policy_id", "sequence_number", name="uq_sim_policy_event_sequence"),
        CheckConstraint("sequence_number > 0", name="ck_sim_policy_event_sequence_positive"),
        CheckConstraint(
            "event_type IN ('SIMULATION_REQUESTED', 'SIMULATED_POLICY_CREATED', "
            "'SIMULATED_POLICY_ACTIVE', 'SIMULATED_POLICY_EXPIRED', "
            "'SIMULATED_POLICY_CANCELLED', 'SIMULATION_FAILED')",
            name="ck_sim_policy_event_type",
        ),
        CheckConstraint("demo_only = true", name="ck_sim_policy_event_demo_only"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("simulated_policies.id", ondelete="CASCADE"), nullable=False
    )
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    demo_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
