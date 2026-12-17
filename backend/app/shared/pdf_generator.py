from typing import Any

from fpdf import FPDF


def _safe_text(val: Any) -> str:
    if val is None:
        return "-"
    # FPDF built-in Helvetica supports Latin-1; replace unsupported unicode cleanly
    return str(val).encode("latin-1", errors="replace").decode("latin-1")


def generate_inspection_pdf(
    *,
    business: dict[str, Any],
    branch: dict[str, Any],
    vehicle: dict[str, Any],
    inspection: dict[str, Any],
) -> bytes:
    """Generate a clean PDF inspection report for a two-wheeler."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _safe_text(f"{business.get('name', 'Iyngaran Motors')} - Vehicle Inspection Report"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        6,
        _safe_text(
            f"Branch: {branch.get('name', '-')} ({branch.get('code', '-')}) | Phone: {business.get('contact_phone', '-')}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(3)

    # Vehicle Summary Box
    pdf.set_fill_color(241, 245, 249)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Vehicle Details", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        95,
        6,
        _safe_text(f"Code: {vehicle.get('vehicle_code')} | Condition: {str(vehicle.get('condition_type', '')).upper()}"),
    )
    pdf.cell(
        95,
        6,
        _safe_text(f"Reg No: {vehicle.get('registration_number') or 'Unregistered (New)'}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        95,
        6,
        _safe_text(f"Make/Model: {vehicle.get('brand')} {vehicle.get('model')} {vehicle.get('variant') or ''}"),
    )
    pdf.cell(
        95,
        6,
        _safe_text(f"Year: {vehicle.get('manufacturing_year')} | Colour: {vehicle.get('colour')}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        95,
        6,
        _safe_text(f"Chassis: {vehicle.get('chassis_number') or '-'}"),
    )
    pdf.cell(
        95,
        6,
        _safe_text(f"Odometer: {inspection.get('odometer_at_inspection_km', vehicle.get('odometer_reading_km', 0))} km"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(3)

    # Inspection Metadata
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Inspection Summary", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        95,
        6,
        _safe_text(f"Inspector: {inspection.get('inspector_name', '-')}"),
    )
    pdf.cell(
        95,
        6,
        _safe_text(f"Date: {str(inspection.get('inspection_date', '-'))[:10]}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        95,
        6,
        _safe_text(f"Overall Rating: {str(inspection.get('overall_rating', 'pending')).upper()}"),
    )
    pdf.cell(
        95,
        6,
        _safe_text(f"Approval Status: {str(inspection.get('approval_status', '')).upper()}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)

    # Categories Table
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Category Checklist & Provenance", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(48, 7, "Category", border=1)
    pdf.cell(28, 7, "Rating", border=1)
    pdf.cell(38, 7, "Source", border=1)
    pdf.cell(76, 7, "Inspector Comments", border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 9)
    for item in inspection.get("categories", []):
        cat_label = _safe_text(item.get("label") or item.get("category_key"))
        rating = _safe_text(str(item.get("rating", "not_applicable")).replace("_", " ").upper())
        source = _safe_text(str(item.get("source_type", "observed")).replace("_", " ").title())
        comments = _safe_text(item.get("comments") or "-")[:90]
        pdf.cell(48, 7, cat_label[:26], border=1)
        pdf.cell(28, 7, rating[:15], border=1)
        pdf.cell(38, 7, source[:20], border=1)
        pdf.cell(76, 7, comments[:44], border=1, new_x="LMARGIN", new_y="NEXT")

    if inspection.get("summary_notes"):
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "General Notes:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 5, _safe_text(inspection["summary_notes"]))

    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(
        0,
        4,
        "Disclaimer: Findings marked 'Declared' reflect seller/owner statements; 'Observed' reflects visual/physical checks by the assigned inspector; 'Independently Verified' reflects documentary/diagnostic verification. Automated summaries never constitute mechanical certification.",
    )

    return bytes(pdf.output())


def _inr(paise: int) -> str:
    return f"INR {paise / 100:,.2f}"


def generate_quotation_pdf(
    *,
    business: dict[str, Any],
    branch: dict[str, Any],
    customer: dict[str, Any],
    vehicle: dict[str, Any],
    quotation: dict[str, Any],
) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _safe_text(f"{business.get('name', 'Iyngaran Motors')} - Vehicle Quotation"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _safe_text(f"Quote #: {quotation.get('quote_number')} | Branch: {branch.get('name', '-')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, _safe_text(f"Valid Until: {quotation.get('valid_until') or '-'}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    pdf.set_fill_color(241, 245, 249)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Customer & Vehicle", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _safe_text(f"Customer: {customer.get('name')} ({customer.get('mobile_number')})"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(
        0,
        6,
        _safe_text(f"Vehicle: {vehicle.get('brand')} {vehicle.get('model')} ({vehicle.get('vehicle_code')}) | Reg: {vehicle.get('registration_number') or 'New'}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Pricing Breakdown", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(120, 7, "Listed Price", border=1)
    pdf.cell(70, 7, _inr(quotation.get("listed_price_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(120, 7, "Quoted Base Price", border=1)
    pdf.cell(70, 7, _inr(quotation.get("quoted_price_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(120, 7, "Discount", border=1)
    pdf.cell(70, 7, _inr(quotation.get("discount_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")
    for ch in quotation.get("additional_charges", []):
        pdf.cell(120, 7, _safe_text(ch.get("label", "Charge")), border=1)
        pdf.cell(70, 7, _inr(ch.get("amount_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(120, 8, "Total Quotation Amount", border=1)
    pdf.cell(70, 8, _inr(quotation.get("total_quote_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 4, "Note: This is a commercial quotation/estimate and not a GST tax invoice.")
    return bytes(pdf.output())


def generate_sale_bill_pdf(
    *,
    business: dict[str, Any],
    branch: dict[str, Any],
    customer: dict[str, Any],
    vehicle: dict[str, Any],
    sale: dict[str, Any],
) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _safe_text(f"{business.get('name', 'Iyngaran Motors')} - Commercial Sale Summary"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _safe_text(f"Sale #: {sale.get('sale_number')} | Status: {str(sale.get('sale_status', '')).upper()} | Payment: {str(sale.get('payment_status', '')).upper()}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, _safe_text(f"Branch: {branch.get('name', '-')} ({branch.get('code', '-')})"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    pdf.set_fill_color(241, 245, 249)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Buyer & Vehicle", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _safe_text(f"Buyer: {customer.get('name')} | Mobile: {customer.get('mobile_number')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, _safe_text(f"Vehicle: {vehicle.get('brand')} {vehicle.get('model')} ({vehicle.get('vehicle_code')}) | Reg: {vehicle.get('registration_number') or 'New'}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Payment Summary", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(120, 7, "Agreed Selling Price", border=1)
    pdf.cell(70, 7, _inr(sale.get("negotiated_selling_price_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(120, 7, "Verified Paid Amount", border=1)
    pdf.cell(70, 7, _inr(sale.get("verified_paid_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(120, 8, "Remaining Balance", border=1)
    pdf.cell(70, 8, _inr(sale.get("pending_amount_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 4, "Notice: This commercial sale summary is not a GST-compliant tax invoice unless GST tax rules and GSTIN validation are separately enabled.")
    return bytes(pdf.output())


def generate_payment_receipt_pdf(
    *,
    business: dict[str, Any],
    customer: dict[str, Any],
    sale: dict[str, Any],
    payment: dict[str, Any],
) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _safe_text(f"{business.get('name', 'Iyngaran Motors')} - Payment Receipt"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _safe_text(f"Receipt #: {payment.get('receipt_number')} | Verification: {str(payment.get('verification_status', '')).upper()}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, _safe_text(f"Sale #: {sale.get('sale_number')} | Date: {str(payment.get('payment_date', '-'))[:10]}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(90, 7, "Received From", border=1)
    pdf.cell(100, 7, _safe_text(f"{customer.get('name')} ({customer.get('mobile_number')})"), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(90, 7, "Payment Method", border=1)
    pdf.cell(100, 7, _safe_text(str(payment.get("payment_method", "")).upper()), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(90, 7, "Transaction Reference", border=1)
    pdf.cell(100, 7, _safe_text(payment.get("transaction_reference") or "-"), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(90, 8, "Amount", border=1)
    pdf.cell(100, 8, _inr(payment.get("amount_paise", 0)), border=1, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
