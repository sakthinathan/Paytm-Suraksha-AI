import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MerchantFeedback(Base):
    """Merchant discovery questionnaire and recommendation usefulness feedback."""

    __tablename__ = "merchant_feedback"
    __table_args__ = (
        CheckConstraint(
            "feedback_type IN ('discovery_survey', 'recommendation_rating', 'irrelevant_report')",
            name="ck_merchant_feedback_type",
        ),
        CheckConstraint(
            "usefulness_rating IS NULL OR usefulness_rating BETWEEN 1 AND 5",
            name="ck_merchant_feedback_rating",
        ),
        Index("ix_merchant_feedback_merchant_created", "merchant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    feedback_type: Mapped[str] = mapped_column(String(32), nullable=False)
    recommendation_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    usefulness_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_relevant: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    operational_challenges: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    insurance_awareness: Mapped[str | None] = mapped_column(String(64), nullable=True)
    protection_concerns: Mapped[str | None] = mapped_column(String(500), nullable=True)
    comment: Mapped[str | None] = mapped_column(String(500), nullable=True)
    consent_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "feedback_type": self.feedback_type,
            "recommendation_category": self.recommendation_category,
            "usefulness_rating": self.usefulness_rating,
            "is_relevant": self.is_relevant,
            "operational_challenges": self.operational_challenges,
            "insurance_awareness": self.insurance_awareness,
            "protection_concerns": self.protection_concerns,
            "comment": self.comment,
            "created_at": self.created_at.isoformat(),
        }
