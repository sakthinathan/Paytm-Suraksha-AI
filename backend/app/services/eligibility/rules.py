from datetime import date
from decimal import Decimal
from typing import Any

from app.schemas.insurance import EligibilityReason, EligibilityStatus
from app.schemas.invoices import InvoiceDocumentData


def evaluate_rules(
    *,
    merchant_active: bool,
    product_current: bool,
    invoice_confirmed: bool,
    invoice: InvoiceDocumentData,
    sum_insured: Decimal,
    sum_insured_min: Decimal,
    sum_insured_max: Decimal,
    configuration: dict[str, Any],
    risk_event_required: bool,
    risk_event_supplied: bool,
    risk_event_qualified: bool,
    today: date,
) -> tuple[EligibilityStatus, list[EligibilityReason]]:
    reasons: list[EligibilityReason] = []

    def reject(code: str, message: str) -> None:
        reasons.append(EligibilityReason(code=code, message=message))

    def review(code: str, message: str) -> None:
        reasons.append(EligibilityReason(code=code, message=message))

    if not merchant_active:
        reject("MERCHANT_INACTIVE", "The merchant account is not active.")
    if not product_current:
        reject(
            "PRODUCT_NOT_CURRENT", "This demo product is inactive or outside its effective dates."
        )
    if not invoice_confirmed:
        reject(
            "INVOICE_NOT_CONFIRMED",
            "Confirm the purchase invoice before requesting an eligibility result.",
        )

    header = invoice.header
    required_fields = configuration.get(
        "required_fields",
        [
            "supplier_name",
            "invoice_number",
            "invoice_date",
            "currency",
            "purchase_category",
            "total_amount",
        ],
    )
    for name in required_fields:
        value = getattr(header, name, None)
        if value is None or (isinstance(value, str) and not value.strip()):
            reject(
                "INVOICE_FIELD_MISSING",
                f"The confirmed invoice is missing {name.replace('_', ' ')}.",
            )

    if header.currency is not None and header.currency not in configuration.get("currencies", []):
        reject(
            "CURRENCY_UNSUPPORTED",
            f"Currency {header.currency} is not supported by this demo product.",
        )
    if header.purchase_category is None:
        review(
            "PURCHASE_CATEGORY_NEEDS_REVIEW",
            "The purchase category is missing and must be reviewed.",
        )
    elif header.purchase_category.value not in configuration.get("purchase_categories", []):
        reject(
            "PURCHASE_CATEGORY_UNSUPPORTED",
            "The invoice category is outside this product's demo rules.",
        )

    if header.invoice_date is not None:
        max_age_days = int(configuration.get("max_invoice_age_days", 120))
        age_days = (today - header.invoice_date).days
        if header.invoice_date > today:
            reject(
                "INVOICE_DATE_IN_FUTURE",
                f"The invoice date ({header.invoice_date.isoformat()}) is later than today ({today.isoformat()}).",
            )
        elif age_days > max_age_days:
            reject(
                "INVOICE_TOO_OLD",
                f"The invoice is {age_days} days old, which exceeds this product's {max_age_days}-day limit "
                f"(invoice date {header.invoice_date.isoformat()}, evaluated on {today.isoformat()}).",
            )
    elif "invoice_date" not in required_fields:
        review(
            "INVOICE_DATE_NEEDS_REVIEW",
            "The invoice date is missing and must be reviewed before eligibility can be confirmed.",
        )

    if header.total_amount is not None:
        valid_total = header.total_amount.is_finite() and header.total_amount > 0
        if not valid_total:
            reject(
                "INVOICE_AMOUNT_INVALID", "The confirmed invoice total must be greater than zero."
            )
        if valid_total and sum_insured > header.total_amount:
            reject(
                "SUM_INSURED_EXCEEDS_INVOICE",
                "The requested sum insured cannot exceed the confirmed invoice total.",
            )

    if not sum_insured.is_finite() or sum_insured <= 0:
        reject("SUM_INSURED_INVALID", "Enter a sum insured greater than zero.")
    elif sum_insured < sum_insured_min or sum_insured > sum_insured_max:
        reject(
            "SUM_INSURED_OUT_OF_RANGE",
            f"The requested sum insured must be between {sum_insured_min:.2f} and {sum_insured_max:.2f} INR.",
        )

    if risk_event_required and not risk_event_supplied:
        review(
            "RISK_EVENT_NEEDS_REVIEW",
            "A qualifying restocking signal is required for this demo product.",
        )
    elif risk_event_required and not risk_event_qualified:
        reject(
            "RISK_EVENT_UNAVAILABLE",
            "The selected event is not a qualifying restocking signal for this merchant.",
        )

    if any(
        reason.code
        in {
            "MERCHANT_INACTIVE",
            "PRODUCT_NOT_CURRENT",
            "INVOICE_NOT_CONFIRMED",
            "INVOICE_FIELD_MISSING",
            "CURRENCY_UNSUPPORTED",
            "PURCHASE_CATEGORY_UNSUPPORTED",
            "INVOICE_DATE_IN_FUTURE",
            "INVOICE_TOO_OLD",
            "INVOICE_AMOUNT_INVALID",
            "SUM_INSURED_EXCEEDS_INVOICE",
            "SUM_INSURED_INVALID",
            "SUM_INSURED_OUT_OF_RANGE",
            "RISK_EVENT_UNAVAILABLE",
        }
        for reason in reasons
    ):
        status = EligibilityStatus.NOT_ELIGIBLE
    elif reasons:
        status = EligibilityStatus.NEEDS_REVIEW
    else:
        status = EligibilityStatus.ELIGIBLE
    return status, reasons
