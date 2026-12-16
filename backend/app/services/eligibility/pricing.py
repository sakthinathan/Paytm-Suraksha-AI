from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.schemas.insurance import IndicativePremium, PremiumTaxLine

CENT = Decimal("0.01")
BPS = Decimal(10000)


def _money(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("Premium calculation received a non-finite amount")
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _basis_points(value: Any) -> int:
    if isinstance(value, bool):
        raise TypeError("Basis points must be an integer")
    parsed = Decimal(str(value))
    if not parsed.is_finite() or parsed != parsed.to_integral_value():
        raise ValueError("Basis points must be a finite integer")
    return int(parsed)


def calculate_indicative_premium(
    *, sum_insured: Decimal, category: str, configuration: dict[str, Any]
) -> IndicativePremium:
    """Calculate an illustrative premium from versioned basis-point configuration."""
    try:
        base_rate = _basis_points(configuration["base_rate_bps"])
        adjustments = configuration["category_adjustment_bps"]
        if not isinstance(adjustments, dict):
            raise TypeError("Category adjustments must be a mapping")
        adjustment = _basis_points(adjustments.get(category, 0))
        minimum = Decimal(str(configuration["minimum_premium"]))
        maximum = Decimal(str(configuration["maximum_premium"]))
        currency = str(configuration["currency"])
        calculation_version = str(configuration["calculation_version"])
        taxes = configuration.get("taxes", [])
        if base_rate < 0 or adjustment < 0 or minimum < 0 or maximum < minimum:
            raise ValueError("Premium configuration contains invalid rates or limits")
        if not minimum.is_finite() or not maximum.is_finite() or not sum_insured.is_finite():
            raise ValueError("Premium configuration contains a non-finite amount")
        if not calculation_version or currency != "INR":
            raise ValueError("Only INR demo premiums are configured")
        if sum_insured <= 0:
            raise ValueError("Sum insured must be greater than zero")
    except (KeyError, TypeError, ValueError, InvalidOperation, AttributeError) as exc:
        raise ValueError("The illustrative premium configuration is invalid") from exc

    effective_rate = base_rate + adjustment
    raw_base = _money(sum_insured * Decimal(effective_rate) / BPS)
    if raw_base < minimum:
        base_premium = _money(minimum)
        limit_adjustment = "MINIMUM_PREMIUM_APPLIED"
    elif raw_base > maximum:
        base_premium = _money(maximum)
        limit_adjustment = "MAXIMUM_PREMIUM_APPLIED"
    else:
        base_premium = raw_base
        limit_adjustment = None

    tax_lines: list[PremiumTaxLine] = []
    total_tax = Decimal("0.00")
    if not isinstance(taxes, list):
        raise TypeError("The illustrative tax configuration is invalid")
    for tax in taxes:
        try:
            name = str(tax["name"])
            rate_bps = _basis_points(tax["rate_bps"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("The illustrative tax configuration is invalid") from exc
        if not name or rate_bps < 0:
            raise ValueError("The illustrative tax configuration is invalid")
        amount = _money(base_premium * Decimal(rate_bps) / BPS)
        tax_lines.append(PremiumTaxLine(name=name, rate_bps=rate_bps, amount=amount))
        total_tax += amount

    return IndicativePremium(
        currency=currency,
        eligible_sum_insured=_money(sum_insured),
        base_rate_bps=base_rate,
        category_adjustment_bps=adjustment,
        effective_rate_bps=effective_rate,
        base_premium_before_limits=raw_base,
        minimum_premium=_money(minimum),
        maximum_premium=_money(maximum),
        limit_adjustment=limit_adjustment,
        base_premium=base_premium,
        tax_breakdown=tax_lines,
        final_indicative_premium=_money(base_premium + total_tax),
        calculation_version=calculation_version,
        explanation=(
            f"Illustrative calculation: {sum_insured:.2f} INR × {effective_rate} basis points, "
            "rounded to the nearest paise; configured minimum/maximum and listed taxes applied."
        ),
    )
