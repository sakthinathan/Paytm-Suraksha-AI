import re
from decimal import ROUND_HALF_UP, Decimal

from app.schemas.invoices import InvoiceDocumentData, InvoiceValidation, ReconciliationDifference

GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
CENT = Decimal("0.01")
TOLERANCE = Decimal("0.02")


def is_fictional_demo_gstin(value: str | None) -> bool:
    """Return True for explicit non-applicable synthetic demo GSTIN placeholders."""
    if not value:
        return False
    normalized = re.sub(r"[\s\-–—]+", " ", value.strip().upper())
    return "NOT APPLICABLE" in normalized and "FICTIONAL DEMO" in normalized


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def validate_invoice(data: InvoiceDocumentData) -> InvoiceValidation:
    errors: list[str] = []
    warnings: list[str] = []
    differences: list[ReconciliationDifference] = []
    header = data.header

    for key, value in (
        ("supplier_gstin", header.supplier_gstin),
        ("merchant_gstin", header.merchant_gstin),
    ):
        if not value:
            continue
        if is_fictional_demo_gstin(value):
            warnings.append(f"{key.upper()}_DEMO_NOT_APPLICABLE")
            continue
        cleaned = value.strip().upper()
        if len(cleaned) != 15:
            errors.append(f"{key.upper()}_LENGTH_INVALID")
        if not GSTIN_PATTERN.fullmatch(cleaned):
            errors.append(f"{key.upper()}_FORMAT_INVALID")
    if header.currency is not None and not re.fullmatch(r"[A-Z]{3}", header.currency):
        errors.append("CURRENCY_FORMAT_INVALID")
    if header.invoice_date is None:
        warnings.append("INVOICE_DATE_MISSING_REVIEW_REQUIRED")

    sum_line_amounts = Decimal(0)
    sum_gst = Decimal(0)
    line_amounts_complete = bool(data.items)

    def compare(field: str, extracted: Decimal | None, calculated: Decimal) -> None:
        if extracted is None:
            warnings.append(f"{field.upper()}_MISSING_REVIEW_REQUIRED")
            return
        delta = _money(extracted - calculated)
        if abs(delta) > TOLERANCE:
            differences.append(
                ReconciliationDifference(
                    field=field,
                    extracted_value=extracted,
                    calculated_value=calculated,
                    difference=delta,
                )
            )
            warnings.append(f"{field.upper()}_RECONCILIATION_MISMATCH")

    for index, item in enumerate(data.items, start=1):
        if item.quantity is not None and item.quantity <= 0:
            errors.append(f"LINE_{index}_QUANTITY_NOT_POSITIVE")
        if item.unit_price is not None and item.unit_price < 0:
            errors.append(f"LINE_{index}_UNIT_PRICE_NEGATIVE")
        for field, amount in (
            ("taxable_amount", item.taxable_amount),
            ("gst_amount", item.gst_amount),
            ("line_total", item.line_total),
        ):
            if amount is not None and amount < 0:
                errors.append(f"LINE_{index}_{field.upper()}_NEGATIVE")
        if item.gst_rate is not None and item.gst_rate < 0:
            errors.append(f"LINE_{index}_GST_RATE_NEGATIVE")
        if item.gst_rate is not None and item.gst_rate > 100:
            errors.append(f"LINE_{index}_GST_RATE_INVALID")

        # Line-item amount: prefer taxable_amount, fall back to line_total when the PDF
        # uses a single pre-tax "Line amount" column.
        line_amount = item.taxable_amount if item.taxable_amount is not None else item.line_total
        if item.quantity is not None and item.unit_price is not None:
            calculated = _money(item.quantity * item.unit_price)
            compare(f"line_{index}_unit_extension", line_amount, calculated)
        if item.taxable_amount is not None and item.gst_rate is not None:
            calculated_gst = _money(item.taxable_amount * item.gst_rate / Decimal(100))
            compare(f"line_{index}_gst_amount", item.gst_amount, calculated_gst)
        if line_amount is not None:
            sum_line_amounts += line_amount
        else:
            line_amounts_complete = False
        if item.gst_amount is not None:
            sum_gst += item.gst_amount
        for field, value, scale in (
            ("quantity", item.quantity, 4),
            ("unit_price", item.unit_price, 2),
            ("taxable_amount", item.taxable_amount, 2),
            ("gst_amount", item.gst_amount, 2),
            ("line_total", item.line_total, 2),
            ("gst_rate", item.gst_rate, 4),
        ):
            if value is not None and max(0, -value.as_tuple().exponent) > scale:
                errors.append(f"LINE_{index}_{field.upper()}_PRECISION_EXCEEDED")

    for field, value in (
        ("subtotal", header.subtotal),
        ("taxable_amount", header.taxable_amount),
        ("cgst", header.cgst),
        ("sgst", header.sgst),
        ("igst", header.igst),
        ("other_charges", header.other_charges),
        ("total_amount", header.total_amount),
    ):
        if value is not None and max(0, -value.as_tuple().exponent) > 2:
            errors.append(f"{field.upper()}_PRECISION_EXCEEDED")

    # B. Subtotal reconciliation: sum(line_amounts) = subtotal / taxable_amount.
    # Never compare pre-tax line-item sums directly against the GST-inclusive grand total.
    if data.items and line_amounts_complete:
        subtotal_target = header.subtotal if header.subtotal is not None else header.taxable_amount
        if subtotal_target is not None:
            compare("subtotal", subtotal_target, _money(sum_line_amounts))
        if header.taxable_amount is not None and header.subtotal is not None and header.taxable_amount != header.subtotal:
            compare("taxable_amount", header.taxable_amount, _money(sum_line_amounts))

    if data.items and all(item.gst_amount is not None for item in data.items):
        components = (header.cgst, header.sgst, header.igst)
        if any(component is not None for component in components):
            compare(
                "line_gst_sum",
                sum((component for component in components if component is not None), Decimal(0)),
                _money(sum_gst),
            )

    # C. Tax & grand total reconciliation:
    # subtotal (or taxable_amount) + CGST + SGST + IGST + other_charges = grand_total
    base_amount = header.subtotal if header.subtotal is not None else header.taxable_amount
    tax_parts = (header.cgst, header.sgst, header.igst)
    if base_amount is not None and any(part is not None for part in tax_parts):
        calculated_total = _money(
            base_amount
            + sum((part for part in tax_parts if part is not None), Decimal(0))
            + (header.other_charges or Decimal(0))
        )
        compare("invoice_total", header.total_amount, calculated_total)
    elif base_amount is not None and header.total_amount is not None and not any(part is not None for part in tax_parts):
        calculated_total = _money(base_amount + (header.other_charges or Decimal(0)))
        compare("invoice_total", header.total_amount, calculated_total)

    if any(
        item.confidence is not None and item.confidence < Decimal("0.60") for item in data.items
    ):
        warnings.append("LOW_CONFIDENCE_LINE_ITEMS_REVIEW_CAREFULLY")
    status = "INVALID" if errors else "REVIEW_REQUIRED" if warnings or differences else "VALID"
    return InvoiceValidation(
        status=status, errors=errors, warnings=warnings, differences=differences
    )
