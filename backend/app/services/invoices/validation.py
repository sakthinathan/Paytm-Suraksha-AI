import re
from decimal import ROUND_HALF_UP, Decimal

from app.schemas.invoices import InvoiceDocumentData, InvoiceValidation, ReconciliationDifference

GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
CENT = Decimal("0.01")
TOLERANCE = Decimal("0.02")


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
        if value:
            cleaned = value.strip().upper()
            if len(cleaned) != 15:
                errors.append(f"{key.upper()}_LENGTH_INVALID")
            if not GSTIN_PATTERN.fullmatch(cleaned):
                errors.append(f"{key.upper()}_FORMAT_INVALID")
    if header.currency and not re.fullmatch(r"[A-Z]{3}", header.currency):
        errors.append("CURRENCY_FORMAT_INVALID")
    if header.invoice_date is None:
        warnings.append("INVOICE_DATE_MISSING_REVIEW_REQUIRED")

    sum_taxable = Decimal(0)
    sum_gst = Decimal(0)
    sum_line_total = Decimal(0)
    taxable_lines_complete = bool(data.items)
    line_totals_complete = bool(data.items)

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
        if item.quantity is not None and item.unit_price is not None:
            calculated = _money(item.quantity * item.unit_price)
            compare(f"line_{index}_unit_extension", item.taxable_amount, calculated)
        if item.taxable_amount is not None and item.gst_rate is not None:
            calculated_gst = _money(item.taxable_amount * item.gst_rate / Decimal(100))
            compare(f"line_{index}_gst_amount", item.gst_amount, calculated_gst)
        if item.taxable_amount is not None:
            sum_taxable += item.taxable_amount
        else:
            taxable_lines_complete = False
        if item.gst_amount is not None:
            sum_gst += item.gst_amount
        if item.line_total is not None:
            sum_line_total += item.line_total
        else:
            line_totals_complete = False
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

    if data.items and taxable_lines_complete:
        compare("line_taxable_sum", header.taxable_amount or header.subtotal, _money(sum_taxable))
        if header.subtotal is not None:
            compare("subtotal", header.subtotal, _money(sum_taxable))
    if data.items and line_totals_complete and header.total_amount is not None:
        compare("line_total_sum", header.total_amount, _money(sum_line_total))
    if data.items and all(item.gst_amount is not None for item in data.items):
        components = (header.cgst, header.sgst, header.igst)
        if all(component is not None for component in components):
            compare(
                "line_gst_sum",
                sum((component for component in components if component is not None), Decimal(0)),
                _money(sum_gst),
            )

    tax_parts = (header.cgst, header.sgst, header.igst)
    if header.taxable_amount is not None and all(part is not None for part in tax_parts):
        calculated_total = _money(
            header.taxable_amount
            + sum((part for part in tax_parts if part is not None), Decimal(0))
            + (header.other_charges or Decimal(0))
        )
        compare("invoice_total", header.total_amount, calculated_total)

    if any(
        item.confidence is not None and item.confidence < Decimal("0.60") for item in data.items
    ):
        warnings.append("LOW_CONFIDENCE_LINE_ITEMS_REVIEW_CAREFULLY")
    status = "INVALID" if errors else "REVIEW_REQUIRED" if warnings or differences else "VALID"
    return InvoiceValidation(
        status=status, errors=errors, warnings=warnings, differences=differences
    )
