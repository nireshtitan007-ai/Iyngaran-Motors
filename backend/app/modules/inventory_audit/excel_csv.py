import csv
import io
from typing import Any

from openpyxl import Workbook, load_workbook

from app.core.exceptions import AppError

EXPORT_HEADERS = [
    "vehicle_id",
    "vehicle_code",
    "branch_code",
    "category",
    "condition_type",
    "brand",
    "model",
    "variant",
    "manufacturing_year",
    "registration_number",
    "engine_number",
    "chassis_number",
    "fuel_type",
    "colour",
    "odometer_reading_km",
    "purchase_price_inr",
    "selling_price_inr",
    "availability_status",
    "public_catalogue_approved",
    "description",
]

TEMPLATE_HEADERS = [
    "vehicle_code",
    "registration_number",
    "odometer_reading_km",
    "colour",
    "variant",
    "condition_type",
    "selling_price_inr",
    "purchase_price_inr",
    "availability_status",
    "public_catalogue_approved",
    "description",
]


def _paise_to_inr_str(paise: int | None) -> str:
    if paise is None:
        return ""
    return f"{paise / 100:.2f}"


def build_inventory_export(
    vehicles: list[dict[str, Any]],
    branches_by_id: dict[str, dict[str, Any]],
    *,
    include_cost: bool,
    file_format: str,
) -> bytes:
    rows: list[list[Any]] = []
    for v in vehicles:
        branch = branches_by_id.get(str(v.get("branch_id")), {})
        rows.append(
            [
                str(v["_id"]),
                v.get("vehicle_code", ""),
                branch.get("code", ""),
                v.get("category", ""),
                v.get("condition_type", ""),
                v.get("brand", ""),
                v.get("model", ""),
                v.get("variant") or "",
                v.get("manufacturing_year", ""),
                v.get("registration_number") or "",
                v.get("engine_number") or "",
                v.get("chassis_number") or "",
                v.get("fuel_type", ""),
                v.get("colour", ""),
                v.get("odometer_reading_km", 0),
                _paise_to_inr_str(v.get("purchase_price_paise")) if include_cost else "",
                _paise_to_inr_str(v.get("selling_price_paise")),
                v.get("availability_status", ""),
                "TRUE" if v.get("public_catalogue_approved") else "FALSE",
                v.get("description") or "",
            ]
        )

    if file_format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(EXPORT_HEADERS)
        writer.writerows(rows)
        return buf.getvalue().encode("utf-8-sig")

    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"
    ws.append(EXPORT_HEADERS)
    for r in rows:
        ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def build_import_template(file_format: str) -> bytes:
    sample_row = [
        "VEH-000001",
        "TN09AB1234",
        "12500",
        "Matte Black",
        "DLX",
        "used",
        "72000",
        "",
        "available",
        "FALSE",
        "Verified odometer during physical yard audit",
    ]
    if file_format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(TEMPLATE_HEADERS)
        writer.writerow(sample_row)
        return buf.getvalue().encode("utf-8-sig")

    wb = Workbook()
    ws = wb.active
    ws.title = "BulkAuditTemplate"
    ws.append(TEMPLATE_HEADERS)
    ws.append(sample_row)

    guide = wb.create_sheet("Instructions")
    guide.append(["Column", "Rule"])
    guide.append(["vehicle_code", "Required (or vehicle_id column). Must match an existing vehicle in your business."])
    guide.append(["availability_status", "Sensitive (requires approval): draft, pending_inspection, under_preparation, available, reserved, returned, archived"])
    guide.append(["selling_price_inr / purchase_price_inr", "Sensitive (requires approval). Numeric INR amount."])
    guide.append(["Forbidden fields", "Never include payment, sale, or ownership transfer columns; sold/delivered vehicles are locked."])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def parse_tabular_upload(data: bytes, filename: str) -> tuple[str, list[dict[str, Any]]]:
    lower = filename.lower()
    if lower.endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise AppError("CSV file has no header row")
        rows: list[dict[str, Any]] = []
        for idx, row in enumerate(reader, start=2):
            cleaned = {str(k).strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k is not None}
            if any(val not in (None, "") for val in cleaned.values()):
                cleaned["_row_number"] = idx
                rows.append(cleaned)
        return "csv", rows

    if lower.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        ws = wb.active
        iter_rows = ws.iter_rows(values_only=True)
        try:
            raw_headers = next(iter_rows)
        except StopIteration as exc:
            raise AppError("XLSX file is empty") from exc
        headers = [str(h).strip().lower() if h is not None else "" for h in raw_headers]
        if not any(headers):
            raise AppError("XLSX file has no valid headers")
        rows = []
        for idx, values in enumerate(iter_rows, start=2):
            row_dict: dict[str, Any] = {}
            has_data = False
            for h, val in zip(headers, values):
                if not h:
                    continue
                if isinstance(val, str):
                    val = val.strip()
                if val not in (None, ""):
                    has_data = True
                row_dict[h] = val
            if has_data:
                row_dict["_row_number"] = idx
                rows.append(row_dict)
        return "xlsx", rows

    raise AppError("Only .csv and .xlsx files are supported for bulk inventory audit")


def build_error_report(errors: list[dict[str, Any]], file_format: str = "csv") -> bytes:
    headers = ["row_number", "vehicle_identifier", "error_code", "error_message"]
    if file_format == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "ImportErrors"
        ws.append(headers)
        for e in errors:
            ws.append([e["row_number"], e.get("vehicle_identifier") or "", e["error_code"], e["error_message"]])
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for e in errors:
        writer.writerow([e["row_number"], e.get("vehicle_identifier") or "", e["error_code"], e["error_message"]])
    return buf.getvalue().encode("utf-8-sig")
