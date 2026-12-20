"""Suraksha Intelligence Engine (SIE): unified merchant context, risk intelligence, and risk graph."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Merchant, PaymentEvent, QuotePreview, RiskEvent
from app.services.recommendations import (
    build_insurance_recommendations,
)

_ALL_RISK_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("fire_and_electrical", "Fire & electrical damage"),
    ("flood_and_water", "Flooding & water damage"),
    ("theft_and_burglary", "Theft & burglary"),
    ("stock_damage_spoilage", "Stock damage & spoilage"),
    ("equipment_breakdown", "Equipment breakdown"),
    ("business_interruption", "Business interruption"),
    ("third_party_liability", "Third-party liability"),
    ("employee_related", "Employee-related risks"),
)


def build_merchant_intelligence_context(db: Session, merchant: Merchant) -> dict[str, Any]:
    """Assemble a unified, consent-safe merchant intelligence representation.

    Strictly distinguishes confirmed invoices, simulated payment events,
    restocking signals, and unverified current inventory.
    """
    recommendations_bundle = build_insurance_recommendations(db, merchant, record_audit=False)
    pi = recommendations_bundle["purchase_intelligence"]

    events = list(
        db.scalars(
            select(PaymentEvent)
            .where(PaymentEvent.merchant_id == merchant.id)
            .order_by(PaymentEvent.event_time.desc())
            .limit(20)
        ).all()
    )
    risk_events = list(
        db.scalars(
            select(RiskEvent)
            .where(RiskEvent.merchant_id == merchant.id)
            .order_by(RiskEvent.evaluated_at.desc())
            .limit(20)
        ).all()
    )
    quotes = list(
        db.scalars(
            select(QuotePreview)
            .where(QuotePreview.merchant_id == merchant.id)
            .order_by(QuotePreview.created_at.desc())
            .limit(10)
        ).all()
    )

    restocking_signals = [r for r in risk_events if r.decision == "POTENTIAL_RESTOCKING"]
    total_sim_amount = sum((Decimal(str(e.amount)) for e in events), Decimal("0.00"))

    missing_info = [
        "Merchant-confirmed current physical stock valuation (historical invoices do not prove current stock)",
        "Shop premises details (owned/rented, fire safety, locks/CCTV)",
        "Details of any existing active insurance policies",
        "Equipment list and age (never inferred from grocery invoices alone)",
    ]

    return {
        "engine_name": "Suraksha Intelligence Engine",
        "merchant_id": str(merchant.id),
        "business_category": merchant.business_type,
        "location": {
            "city": merchant.city,
            "state": merchant.state,
        },
        "confirmed_purchase_categories": pi["detected_categories"],
        "purchase_intelligence": pi,
        "payment_activity_signals": {
            "event_count": len(events),
            "total_simulated_amount": str(total_sim_amount.quantize(Decimal("0.01"))),
            "latest_event_at": events[0].event_time.isoformat() if events else None,
            "source": "SIMULATOR",
            "disclosure": "Synthetic demo payment events only; not real payment rail data.",
        },
        "restocking_signals": {
            "signal_count": len(restocking_signals),
            "latest_signal_at": (
                restocking_signals[0].evaluated_at.isoformat() if restocking_signals else None
            ),
            "note": "Restocking signals do not prove current stock ownership.",
        },
        "known_equipment_and_premises": None,  # Requires explicit merchant input
        "merchant_current_inventory_valuation": None,  # Requires explicit merchant input
        "existing_insurance_information": None,
        "recent_quotes_count": len(quotes),
        "missing_information": missing_info,
        "recommendations_bundle": recommendations_bundle,
        "generated_at": datetime.now(UTC).isoformat(),
    }


def assess_merchant_risks(context: dict[str, Any]) -> list[dict[str, Any]]:
    """Produce explainable, non-actuarial risk intelligence assessments."""
    pi = context["purchase_intelligence"]
    categories = set(pi["detected_categories"])
    has_confirmed_invoices = pi["confirmed_invoice_count"] > 0
    has_restocking = context["restocking_signals"]["signal_count"] > 0
    business_type = (context["business_category"] or "").lower()
    is_electronics = "electronic" in business_type or "electronics" in categories
    is_perishable = "perishable_goods" in categories
    freshness = pi["latest_confirmed_at"]

    assessments: list[dict[str, Any]] = []
    for key, label in _ALL_RISK_CATEGORIES:
        evidence: list[str] = []
        source = "merchant_profile"
        status = "NOT_ENOUGH_INFORMATION"
        missing: list[str] = []
        questions: list[str] = []

        if key in {"fire_and_electrical", "flood_and_water", "theft_and_burglary"}:
            if has_confirmed_invoices:
                evidence.append(
                    f"Confirmed supplier purchases total INR {pi['total_confirmed_purchase_spend']} "
                    f"across {pi['confirmed_invoice_count']} invoice(s)."
                )
                source = "confirmed_invoices"
                status = "POTENTIAL_EXPOSURE"
            else:
                evidence.append(f"Merchant business type is {context['business_category']}.")
                status = "INFORMATION_REQUIRED"
            if has_restocking:
                evidence.append(
                    f"{context['restocking_signals']['signal_count']} simulated restocking signal(s) observed."
                )
            missing = [
                "Premises construction, fire-safety equipment, and flood-zone history",
                "Current physical stock on hand",
            ]
            questions = [
                "Do you have fire extinguishers, shutters, or CCTV installed at your shop?",
                "What is your approximate current stock value at the premises?",
            ]
        elif key == "stock_damage_spoilage":
            if is_perishable or "cooking_oil" in categories or "packaged_food" in categories:
                evidence.append(
                    f"Confirmed purchases include {', '.join(c.replace('_', ' ') for c in sorted(categories))}."
                )
                source = "confirmed_invoices"
                status = "EVIDENCE_AVAILABLE" if is_perishable else "POTENTIAL_EXPOSURE"
            else:
                status = "INFORMATION_REQUIRED"
            missing = ["Storage conditions and shelf-life turnover", "Whether refrigeration is used"]
            questions = ["Do you store perishable goods requiring cold storage?"]
        elif key == "equipment_breakdown":
            if is_electronics:
                evidence.append("Electronics business category or confirmed electronics purchases observed.")
                source = "confirmed_invoices"
                status = "POTENTIAL_EXPOSURE"
            else:
                evidence.append("No confirmed equipment or refrigeration assets recorded.")
                status = "NOT_ENOUGH_INFORMATION"
            missing = ["Confirmed equipment list, serial/invoice records, and equipment age"]
            questions = ["Do you operate refrigeration, POS hardware, or electrical machinery?"]
        elif key == "business_interruption":
            if has_confirmed_invoices or context["payment_activity_signals"]["event_count"] > 0:
                evidence.append("Ongoing retail purchase/payment activity observed.")
                status = "POTENTIAL_EXPOSURE"
            else:
                status = "NOT_ENOUGH_INFORMATION"
            missing = ["Average monthly revenue and fixed operating expenses"]
            questions = ["How many days of closure would materially impact your shop operations?"]
        else:
            evidence.append("No specific incident or workforce data recorded in prototype.")
            status = "NOT_ENOUGH_INFORMATION"
            missing = ["Customer footfall / third-party premises exposure or employee headcount"]
            questions = ["How many staff work at your premises?"]

        assessments.append(
            {
                "risk_category": key,
                "label": label,
                "exposure_status": status,
                "is_confirmed": False,  # Never an actuarial or confirmed loss score
                "supporting_evidence": evidence,
                "evidence_source": source,
                "evidence_freshness": freshness,
                "missing_information": missing,
                "questions_for_merchant": questions,
            }
        )
    return assessments


def build_risk_graph(
    context: dict[str, Any],
    risks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build an explainable node-and-edge graph linking evidence -> activity -> exposure -> category -> product."""
    pi = context["purchase_intelligence"]
    recs = context["recommendations_bundle"]["recommendations"]
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    evidence_id = "node_evidence"
    evidence_detail = (
        f"{pi['confirmed_invoice_count']} confirmed invoice(s) totaling INR {pi['total_confirmed_purchase_spend']}"
        if pi["confirmed_invoice_count"] > 0
        else f"Merchant profile ({context['business_category']}); no confirmed invoices yet"
    )
    nodes.append(
        {
            "id": evidence_id,
            "stage": "EVIDENCE",
            "title": "Merchant Evidence",
            "summary": evidence_detail,
            "evidence": pi["suppliers"] or [context["business_category"]],
        }
    )

    activity_id = "node_activity"
    cats_text = (
        ", ".join(c.replace("_", " ") for c in pi["detected_categories"])
        if pi["detected_categories"]
        else context["business_category"]
    )
    nodes.append(
        {
            "id": activity_id,
            "stage": "ACTIVITY",
            "title": "Business Activity",
            "summary": f"{context['business_category']} · {cats_text}",
            "evidence": [
                f"Detected categories: {cats_text}",
                f"Simulated restocking signals: {context['restocking_signals']['signal_count']}",
            ],
        }
    )
    edges.append({"from_id": evidence_id, "to_id": activity_id, "relation": "informs"})

    top_risks = [r for r in risks if r["exposure_status"] in {"EVIDENCE_AVAILABLE", "POTENTIAL_EXPOSURE"}][:3]
    if not top_risks:
        top_risks = risks[:2]

    for risk in top_risks:
        r_id = f"risk_{risk['risk_category']}"
        nodes.append(
            {
                "id": r_id,
                "stage": "EXPOSURE",
                "title": risk["label"],
                "summary": risk["exposure_status"].replace("_", " "),
                "evidence": risk["supporting_evidence"],
            }
        )
        edges.append({"from_id": activity_id, "to_id": r_id, "relation": "indicates_potential"})

    for rec in recs:
        c_id = f"cat_{rec['category']}"
        nodes.append(
            {
                "id": c_id,
                "stage": "CATEGORY",
                "title": rec["title"],
                "summary": "Available in catalogue" if rec["catalogue_available"] else "Illustrative only",
                "evidence": rec["evidence"],
            }
        )
        for risk in top_risks:
            edges.append({"from_id": f"risk_{risk['risk_category']}", "to_id": c_id, "relation": "addressed_by"})
        if rec["catalogue_available"] and rec["matching_product_code"]:
            p_id = f"prod_{rec['matching_product_code']}"
            nodes.append(
                {
                    "id": p_id,
                    "stage": "PRODUCT",
                    "title": rec["matching_product_name"] or rec["matching_product_code"],
                    "summary": f"Demo catalogue {rec['catalogue_version'] or 'v1'}",
                    "evidence": [f"Exclusions: {', '.join(rec['key_exclusions'][:2])}"],
                }
            )
            edges.append({"from_id": c_id, "to_id": p_id, "relation": "matches_catalogue"})

    return {"nodes": nodes, "edges": edges}


def get_full_merchant_intelligence(
    db: Session,
    merchant: Merchant,
    *,
    actor_auth_user_id: uuid.UUID | None = None,
    record_audit: bool = False,
) -> dict[str, Any]:
    context = build_merchant_intelligence_context(db, merchant)
    risks = assess_merchant_risks(context)
    risk_graph = build_risk_graph(context, risks)
    if record_audit and actor_auth_user_id is not None:
        db.add(
            AuditLog(
                merchant_id=merchant.id,
                actor_auth_user_id=actor_auth_user_id,
                action="intelligence.engine_evaluated",
                entity_type="merchant",
                entity_id=merchant.id,
                details={
                    "confirmed_invoice_count": context["purchase_intelligence"]["confirmed_invoice_count"],
                    "risk_count": len(risks),
                    "recommendation_count": len(context["recommendations_bundle"]["recommendations"]),
                    "demo_only": True,
                },
            )
        )
        db.commit()
    return {
        "context": context,
        "risk_assessments": risks,
        "risk_graph": risk_graph,
        "recommendations": context["recommendations_bundle"]["recommendations"],
        "disclosures": ["DEMO ONLY", "SIMULATED", "NON-BINDING", "NO ACTIVE INSURANCE COVERAGE"],
    }
