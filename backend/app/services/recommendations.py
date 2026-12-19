"""Normalized merchant purchase intelligence and deterministic insurance recommendations.

Strictly uses merchant-confirmed invoice values only. Unconfirmed AI extractions
are excluded and counted separately so merchants understand data freshness.
AI explanations never invent premiums, coverage amounts, insurers, or policy terms.
"""

from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Invoice, InvoiceExtraction, Merchant
from app.models.insurance import InsuranceProduct, InsuranceProductVersion

_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("packaged_food", ("rice", "flour", "wheat", "atta", "dal", "sugar", "packaged", "grocery", "biscuit", "noodle")),
    ("cooking_oil", ("oil", "sunflower", "ghee", "mustard oil", "refined")),
    ("perishable_goods", ("milk", "dairy", "butter", "cheese", "paneer", "curd", "frozen", "ice cream", "vegetable", "fruit")),
    ("electronics", ("mobile", "phone", "laptop", "charger", "cable", "electronics", "headphone", "tablet", "battery", "tv", "appliance")),
    ("beverages", ("tea", "coffee", "juice", "beverage", "water bottle", "soft drink")),
    ("personal_care", ("soap", "shampoo", "detergent", "toothpaste", "hygiene")),
)

_RISK_PROFILES: dict[str, list[str]] = {
    "packaged_food": ["Fire and electrical damage", "Flooding and water damage", "Theft and burglary", "Stock damage"],
    "cooking_oil": ["Fire and electrical damage", "Leakage or spoilage", "Theft and burglary"],
    "perishable_goods": ["Stock deterioration", "Spoilage during outages"],
    "electronics": ["Theft and burglary", "Fire and electrical damage", "Accidental equipment damage"],
    "beverages": ["Stock damage", "Flooding and water damage", "Theft and burglary"],
    "personal_care": ["Fire and electrical damage", "Flooding and water damage", "Theft and burglary"],
}

_STANDARD_MISSING_INFO = [
    "Current physical stock value (historical purchases do not prove current stock on hand)",
    "Shop premises ownership or tenancy details and security setup",
    "Any existing insurance policies or active coverage",
]


def _classify_category(description: str | None, explicit_category: str | None) -> str:
    text = f"{description or ''} {explicit_category or ''}".lower()
    for category, keywords in _CATEGORY_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return category
    cleaned = (explicit_category or "").strip().lower().replace(" ", "_")
    return cleaned or "general_merchandise"


def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def build_purchase_intelligence(db: Session, merchant: Merchant) -> dict[str, Any]:
    """Build normalized purchase intelligence strictly from confirmed invoices.

    Deduplicates repeated uploads by file_sha256 and reads only the latest
    extraction version per confirmed invoice so totals are never double-counted.
    """
    all_invoices = list(
        db.scalars(
            select(Invoice)
            .where(Invoice.merchant_id == merchant.id)
            .order_by(Invoice.confirmed_at.desc(), Invoice.uploaded_at.desc())
        ).all()
    )

    confirmed_invoices = [inv for inv in all_invoices if inv.status == "CONFIRMED"]
    unconfirmed_count = sum(1 for inv in all_invoices if inv.status != "CONFIRMED")

    seen_hashes: set[str] = set()
    normalized_items: list[dict[str, Any]] = []
    suppliers: set[str] = set()
    categories_set: set[str] = set()
    total_confirmed_spend = Decimal("0.00")
    total_tax = Decimal("0.00")
    latest_confirmed_at: str | None = None
    deduped_count = 0

    for invoice in confirmed_invoices:
        if invoice.file_sha256 in seen_hashes:
            continue
        seen_hashes.add(invoice.file_sha256)
        extraction = db.scalar(
            select(InvoiceExtraction)
            .where(InvoiceExtraction.invoice_id == invoice.id)
            .order_by(InvoiceExtraction.extraction_version.desc())
            .limit(1)
        )
        if extraction is None or not isinstance(extraction.reviewed_output, dict):
            continue

        deduped_count += 1
        if latest_confirmed_at is None and invoice.confirmed_at is not None:
            latest_confirmed_at = invoice.confirmed_at.isoformat()

        reviewed = extraction.reviewed_output
        header = reviewed.get("header") if isinstance(reviewed.get("header"), dict) else {}
        items = reviewed.get("items") if isinstance(reviewed.get("items"), list) else []

        supplier = header.get("supplier_name")
        if isinstance(supplier, str) and supplier.strip():
            suppliers.add(supplier.strip())

        inv_total = _to_decimal(header.get("total_amount"))
        if inv_total is not None:
            total_confirmed_spend += inv_total

        for tax_key in ("cgst", "sgst", "igst"):
            tax_val = _to_decimal(header.get(tax_key))
            if tax_val is not None:
                total_tax += tax_val

        for raw_item in items:
            if not isinstance(raw_item, dict):
                continue
            description = raw_item.get("description")
            category = _classify_category(description, raw_item.get("product_category"))
            categories_set.add(category)
            line_amount = raw_item.get("taxable_amount")
            if line_amount is None:
                line_amount = raw_item.get("line_total")
            normalized_items.append(
                {
                    "invoice_id": str(invoice.id),
                    "invoice_number": header.get("invoice_number"),
                    "purchase_date": header.get("invoice_date"),
                    "supplier_name": supplier,
                    "product_name": description,
                    "category": category,
                    "quantity": str(raw_item["quantity"]) if raw_item.get("quantity") is not None else None,
                    "unit": raw_item.get("unit"),
                    "unit_price": str(raw_item["unit_price"]) if raw_item.get("unit_price") is not None else None,
                    "line_amount": str(line_amount) if line_amount is not None else None,
                    "invoice_status": invoice.status,
                    "review_status": "MERCHANT_CONFIRMED",
                    "data_basis": "HISTORICAL_CONFIRMED_PURCHASE",
                    "extraction_confidence": (
                        str(raw_item["confidence"]) if raw_item.get("confidence") is not None else None
                    ),
                }
            )

    return {
        "merchant_business_type": merchant.business_type,
        "confirmed_invoice_count": deduped_count,
        "unconfirmed_invoice_count": unconfirmed_count,
        "total_confirmed_purchase_spend": str(total_confirmed_spend.quantize(Decimal("0.01"))),
        "total_confirmed_tax": str(total_tax.quantize(Decimal("0.01"))),
        "suppliers": sorted(suppliers),
        "detected_categories": sorted(categories_set),
        "normalized_items": normalized_items,
        "latest_confirmed_at": latest_confirmed_at,
        "data_basis": "HISTORICAL_CONFIRMED_PURCHASES",
        "inventory_distinction": {
            "historical_purchases": "Confirmed supplier invoice totals used as business context only.",
            "estimated_inventory": "Not computed automatically; requires merchant sales turnover inputs.",
            "verified_current_inventory": "Not verified; merchant must confirm current stock on hand.",
        },
    }


def _find_catalogue_match(
    versions: list[tuple[InsuranceProduct, InsuranceProductVersion]],
    keywords: tuple[str, ...],
) -> tuple[InsuranceProduct, InsuranceProductVersion] | None:
    for product, version in versions:
        haystack = f"{product.product_code} {version.name} {version.description} {version.category}".lower()
        if any(keyword in haystack for keyword in keywords):
            return product, version
    return None


def build_insurance_recommendations(
    db: Session,
    merchant: Merchant,
    *,
    actor_auth_user_id: uuid.UUID | None = None,
    record_audit: bool = False,
) -> dict[str, Any]:
    """Generate grounded, non-binding insurance category recommendations.

    Uses only merchant profile and merchant-confirmed invoice intelligence.
    Never infers refrigeration equipment solely from grocery invoices.
    Never claims the merchant is uninsured or that invoices prove current stock.
    """
    intelligence = build_purchase_intelligence(db, merchant)
    categories = set(intelligence["detected_categories"])
    business_type = (merchant.business_type or "").lower()

    active_rows = list(
        db.execute(
            select(InsuranceProduct, InsuranceProductVersion)
            .join(
                InsuranceProductVersion,
                InsuranceProductVersion.product_id == InsuranceProduct.id,
            )
            .where(
                InsuranceProduct.active.is_(True),
                InsuranceProductVersion.active.is_(True),
            )
            .order_by(InsuranceProductVersion.effective_from.desc())
        ).all()
    )

    potential_risks: list[str] = []
    for cat in sorted(categories):
        for risk in _RISK_PROFILES.get(cat, []):
            if risk not in potential_risks:
                potential_risks.append(risk)
    if not potential_risks:
        potential_risks = [
            "Fire and electrical damage",
            "Flooding and water damage",
            "Theft and burglary",
        ]

    recommendations: list[dict[str, Any]] = []
    has_confirmed = intelligence["confirmed_invoice_count"] > 0
    is_kirana = any(term in business_type for term in ("kirana", "grocery", "retail", "general", "supermarket"))
    is_electronics = any(term in business_type for term in ("electronic", "mobile", "phone", "appliance")) or "electronics" in categories

    def _add_recommendation(
        *,
        category: str,
        title: str,
        relevance_reason: str,
        risks_addressed: list[str],
        match_keywords: tuple[str, ...],
        extra_missing: list[str] | None = None,
        fallback_exclusions: list[str] | None = None,
    ) -> None:
        match = _find_catalogue_match(active_rows, match_keywords)
        evidence = [
            f"Merchant business type: {merchant.business_type}",
            (
                f"Confirmed purchase records: {intelligence['confirmed_invoice_count']} invoice(s), "
                f"INR {intelligence['total_confirmed_purchase_spend']}"
                if has_confirmed
                else "No merchant-confirmed invoices available yet"
            ),
        ]
        if intelligence["detected_categories"]:
            evidence.append(
                f"Observed purchase categories: {', '.join(c.replace('_', ' ') for c in intelligence['detected_categories'])}"
            )
        missing = list(_STANDARD_MISSING_INFO)
        if extra_missing:
            missing.extend(extra_missing)
        exclusions = (
            list(match[1].exclusions)
            if match is not None and match[1].exclusions
            else (fallback_exclusions or ["Refer to licensed insurer policy wording; not available in demo catalogue."])
        )
        recommendations.append(
            {
                "category": category,
                "title": title,
                "relevance_reason": relevance_reason,
                "evidence": evidence,
                "risks_addressed": risks_addressed,
                "key_exclusions": exclusions,
                "missing_information": missing,
                "catalogue_available": match is not None,
                "matching_product_code": match[0].product_code if match is not None else None,
                "matching_product_id": str(match[0].id) if match is not None else None,
                "matching_product_name": match[1].name if match is not None else None,
                "catalogue_version": match[1].version if match is not None else None,
                "quote_available": match is not None and has_confirmed,
                "data_freshness": intelligence["latest_confirmed_at"],
                "data_basis": "MERCHANT_CONFIRMED_PURCHASES" if has_confirmed else "MERCHANT_PROFILE_ONLY",
                "demo_only": True,
                "disclosures": ["DEMO ONLY", "SIMULATED", "NON-BINDING", "NO ACTIVE INSURANCE COVERAGE"],
            }
        )

    # Stock protection (relevant to kirana, grocery, packaged food, electronics, and confirmed purchases)
    if is_kirana or is_electronics or categories:
        cat_label = (
            ", ".join(c.replace("_", " ") for c in intelligence["detected_categories"])
            if intelligence["detected_categories"]
            else merchant.business_type
        )
        reason = (
            f"Your confirmed purchase records include {cat_label}. "
            "Stock protection may be relevant to your business. "
            "Please confirm your current stock value, premises details and existing coverage before considering a quote."
            if has_confirmed
            else f"Based on your business category ({merchant.business_type}), stock protection may be worth exploring once you confirm supplier invoices."
        )
        _add_recommendation(
            category="STOCK_PROTECTION",
            title="Merchant Stock Protection",
            relevance_reason=reason,
            risks_addressed=["Fire and electrical damage", "Flooding and water damage", "Theft and burglary", "Stock damage"],
            match_keywords=("stock", "inventory", "shop"),
        )

    # Goods in transit (when confirmed supplier purchases exist)
    if has_confirmed:
        _add_recommendation(
            category="GOODS_IN_TRANSIT",
            title="Goods-in-Transit Protection",
            relevance_reason=(
                "Your confirmed supplier purchase records show stock replenishment orders. "
                "Transit protection may be relevant if goods are transported at your risk between suppliers and your shop."
            ),
            risks_addressed=["Damage during transit", "Loss or theft in transit"],
            match_keywords=("transit", "goods"),
            extra_missing=["Confirm whether delivery risk rests with you or the supplier"],
        )

    # Electronics / equipment protection (only when electronics business or confirmed electronics items)
    if is_electronics:
        _add_recommendation(
            category="EQUIPMENT_PROTECTION",
            title="Equipment & Electronics Protection",
            relevance_reason=(
                "Your business category or confirmed purchases include electronics. "
                "Equipment or fire/burglary cover may be relevant subject to insurer availability."
            ),
            risks_addressed=["Electrical breakdown", "Theft and burglary", "Fire damage"],
            match_keywords=("equipment", "electronic"),
            extra_missing=["Asset register and age of insured equipment"],
            fallback_exclusions=["Not currently available in the demo catalogue; illustrative guidance only."],
        )

    # Shop & business interruption (always transparent about catalogue availability)
    if is_kirana and not any(r["category"] == "BUSINESS_INTERRUPTION" for r in recommendations):
        _add_recommendation(
            category="BUSINESS_INTERRUPTION",
            title="Business Interruption Cover",
            relevance_reason=(
                "Retail shops that rely on daily walk-in sales may consider business interruption cover "
                "to explore protection against temporary closure after an insured event."
            ),
            risks_addressed=["Temporary revenue interruption following an insured loss"],
            match_keywords=("interruption", "business_interruption"),
            extra_missing=["Average monthly revenue and fixed operating expenses"],
            fallback_exclusions=["Not currently available in the demo catalogue; illustrative category only."],
        )

    catalogue_versions = sorted({f"{p.product_code}:{v.version}" for p, v in active_rows})
    if record_audit and actor_auth_user_id is not None:
        db.add(
            AuditLog(
                merchant_id=merchant.id,
                actor_auth_user_id=actor_auth_user_id,
                action="insurance.insights_generated",
                entity_type="merchant",
                entity_id=merchant.id,
                details={
                    "confirmed_invoice_count": intelligence["confirmed_invoice_count"],
                    "detected_categories": intelligence["detected_categories"],
                    "catalogue_versions": catalogue_versions,
                    "recommendation_count": len(recommendations),
                    "demo_only": True,
                },
            )
        )
        db.commit()

    return {
        "merchant_business_type": merchant.business_type,
        "purchase_intelligence": intelligence,
        "potential_risk_categories": potential_risks,
        "recommendations": recommendations,
        "catalogue_versions": catalogue_versions,
        "disclosures": ["DEMO ONLY", "SIMULATED", "NON-BINDING", "NO ACTIVE INSURANCE COVERAGE"],
    }
