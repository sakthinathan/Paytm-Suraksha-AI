from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models import PaymentEvent
from app.schemas.events import EventDecision


class EventRuleConfiguration(BaseModel):
    minimum_amount: Decimal = Field(gt=0)
    rolling_window_seconds: int = Field(gt=0)
    daily_opportunity_limit: int = Field(gt=0)
    minimum_interval_seconds: int = Field(ge=0)
    supported_event_types: list[str]
    supported_categories: list[str]


@dataclass(frozen=True)
class RuleDecision:
    decision: EventDecision
    eligible: bool
    reason_codes: list[str]
    suppression_reason: str | None = None


def evaluate_rules(
    event: PaymentEvent,
    configuration: EventRuleConfiguration,
    *,
    duplicate: bool,
    previously_surfaced: bool,
    recent_opportunity_count: int,
    latest_opportunity_at: datetime | None,
    evaluated_at: datetime,
) -> RuleDecision:
    if event.event_type not in configuration.supported_event_types:
        return RuleDecision(EventDecision.NOT_ELIGIBLE, False, ["EVENT_TYPE_NOT_SUPPORTED"])
    if event.amount < configuration.minimum_amount:
        return RuleDecision(EventDecision.NOT_ELIGIBLE, False, ["AMOUNT_BELOW_MINIMUM"])
    if event.category not in configuration.supported_categories:
        return RuleDecision(EventDecision.NOT_ELIGIBLE, False, ["CATEGORY_NOT_SUPPORTED"])
    if not event.merchant_reference:
        return RuleDecision(EventDecision.NOT_ELIGIBLE, False, ["SUPPLIER_REFERENCE_REQUIRED"])
    if previously_surfaced:
        return RuleDecision(
            EventDecision.SUPPRESSED,
            False,
            ["ONE_OPPORTUNITY_PER_PAYMENT_EVENT"],
            "This originating payment event already has a surfaced opportunity.",
        )
    if duplicate:
        return RuleDecision(
            EventDecision.SUPPRESSED,
            False,
            ["DUPLICATE_PAYMENT_EVENT"],
            "An equivalent supplier payment has already been evaluated.",
        )
    if recent_opportunity_count >= configuration.daily_opportunity_limit:
        return RuleDecision(
            EventDecision.SUPPRESSED,
            False,
            ["ROLLING_24H_OPPORTUNITY_LIMIT"],
            "The merchant demo limit for surfaced opportunities in the rolling window was reached.",
        )
    if latest_opportunity_at is not None:
        interval = (evaluated_at - latest_opportunity_at).total_seconds()
        if interval < configuration.minimum_interval_seconds:
            return RuleDecision(
                EventDecision.SUPPRESSED,
                False,
                ["MINIMUM_OPPORTUNITY_INTERVAL"],
                "The minimum interval between surfaced demo opportunities has not elapsed.",
            )
    return RuleDecision(
        EventDecision.POTENTIAL_RESTOCKING,
        True,
        ["SUPPLIER_PAYMENT", "AMOUNT_THRESHOLD_MET", "SUPPORTED_RESTOCKING_CATEGORY"],
    )
