"""Deterministic What-If Insurance Scenario Simulator."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.insurance import InsuranceProduct, InsuranceProductVersion

CENT = Decimal("0.01")

SCENARIO_DEFINITIONS = {
    "fire_damage": {
        "title": "What if fire damages my shop?",
        "product_keywords": ("stock", "shop", "fire"),
    },
    "stock_damage": {
        "title": "What if eligible stock is damaged?",
        "product_keywords": ("stock", "inventory"),
    },
    "business_interruption": {
        "title": "What if my shop cannot operate for several days?",
        "product_keywords": ("interruption", "business_interruption"),
    },
    "stock_increase": {
        "title": "What if I increase my insured stock value?",
        "product_keywords": ("stock", "inventory"),
    },
    "deductible_change": {
        "title": "What if I choose a different deductible?",
        "product_keywords": ("stock", "inventory"),
    },
}


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def simulate_what_if_scenario(
    db: Session,
    *,
    scenario_type: str,
    hypothetical_loss: Decimal,
    coverage_limit: Decimal,
    custom_deductible: Decimal | None = None,
    closure_days: int | None = None,
) -> dict[str, Any]:
    """Run deterministic scenario math against actual active demo catalogue rules.

    Never implies a guaranteed claim payout. If the demo catalogue does not support
    a scenario (e.g., business interruption), explicitly returns supported=False.
    """
    definition = SCENARIO_DEFINITIONS.get(scenario_type)
    if definition is None:
        return {
            "scenario_type": scenario_type,
            "supported": False,
            "title": "Unsupported scenario",
            "limitation_reason": f"Unknown scenario type '{scenario_type}'.",
            "disclosures": ["DEMO ONLY", "SIMULATED", "NON-BINDING", "NOT A GUARANTEED CLAIM PAYOUT"],
        }

    rows = list(
        db.execute(
            select(InsuranceProduct, InsuranceProductVersion)
            .join(InsuranceProductVersion, InsuranceProductVersion.product_id == InsuranceProduct.id)
            .where(InsuranceProduct.active.is_(True), InsuranceProductVersion.active.is_(True))
            .order_by(InsuranceProductVersion.effective_from.desc())
        ).all()
    )

    matched: tuple[InsuranceProduct, InsuranceProductVersion] | None = None
    keywords = definition["product_keywords"]
    for prod, ver in rows:
        haystack = f"{prod.product_code} {ver.name} {ver.category} {ver.description}".lower()
        if any(k in haystack for k in keywords):
            matched = (prod, ver)
            break

    if matched is None:
        return {
            "scenario_type": scenario_type,
            "title": definition["title"],
            "supported": False,
            "product_code": None,
            "product_name": None,
            "hypothetical_loss": str(_money(hypothetical_loss)),
            "coverage_limit": str(_money(coverage_limit)),
            "deductible": None,
            "illustrative_payable": None,
            "applicable_exclusions": [],
            "assumptions": [
                f"Closure days requested: {closure_days}" if closure_days else "No matching product in demo catalogue."
            ],
            "limitation_reason": (
                "No active product in the current demo catalogue supports deterministic payout calculation "
                "for this scenario. Actual cover and terms depend on a licensed insurer."
            ),
            "disclosures": ["DEMO ONLY", "SIMULATED", "NON-BINDING", "NOT A GUARANTEED CLAIM PAYOUT"],
        }

    product, version = matched
    effective_limit = min(max(coverage_limit, version.sum_insured_min), version.sum_insured_max)
    deductible = custom_deductible if custom_deductible is not None else version.deductible
    deductible = max(Decimal("0.00"), deductible)
    capped_loss = min(max(Decimal("0.00"), hypothetical_loss), effective_limit)
    illustrative_payable = _money(max(Decimal("0.00"), capped_loss - deductible))

    assumptions = [
        f"Assumes hypothetical eligible loss of INR {_money(hypothetical_loss)} falls within covered perils.",
        f"Coverage limit clamped to demo catalogue bounds (INR {version.sum_insured_min} to INR {version.sum_insured_max}).",
        f"Illustrative deductible applied: INR {_money(deductible)}.",
        "Underwriting, claim admissibility, depreciation, and survey assessment are NOT modeled.",
    ]
    if closure_days is not None:
        assumptions.append(f"Closure duration noted: {closure_days} day(s) (stock product does not cover lost revenue).")

    return {
        "scenario_type": scenario_type,
        "title": definition["title"],
        "supported": True,
        "product_code": product.product_code,
        "product_name": version.name,
        "catalogue_version": version.version,
        "hypothetical_loss": str(_money(hypothetical_loss)),
        "coverage_limit": str(_money(effective_limit)),
        "deductible": str(_money(deductible)),
        "illustrative_payable": str(illustrative_payable),
        "applicable_exclusions": list(version.exclusions),
        "assumptions": assumptions,
        "limitation_reason": (
            "Illustrative arithmetic only: capped_loss - deductible. "
            "Not an insurer commitment or guaranteed claim payout."
        ),
        "disclosures": ["DEMO ONLY", "SIMULATED", "NON-BINDING", "NOT A GUARANTEED CLAIM PAYOUT"],
    }
