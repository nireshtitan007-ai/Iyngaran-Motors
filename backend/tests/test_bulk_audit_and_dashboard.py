import csv
import io

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_excel_csv_bulk_audit_safety_approvals_history_and_dashboard(client: AsyncClient) -> None:
    # Setup Owner + Inventory Manager + 2 branches
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Audit Owner", "email": "audit.owner@iyngaran.in", "password": "Password123!"},
    )
    owner_token = reg.json()["access_token"]
    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Audit Test Motors",
            "business_type": "used_dealer",
            "contact_phone": "9876543210",
            "contact_email": "audit.owner@iyngaran.in",
            "address": {"line1": "1 Rd", "city": "Madurai", "state": "TN", "pincode": "625001"},
        },
    )
    biz_id = onboard.json()["business"]["id"]
    branch_id = onboard.json()["hq_branch"]["id"]
    owner_headers = {"Authorization": f"Bearer {owner_token}", "X-Business-Id": biz_id}

    await client.post(
        "/api/v1/rbac/members",
        headers=owner_headers,
        json={
            "email": "inv@iyngaran.in",
            "full_name": "Kiran Inventory",
            "role_key": "inventory_manager",
            "branch_ids": [branch_id],
            "temporary_password": "InvPassword123!",
        },
    )
    inv_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "inv@iyngaran.in", "password": "InvPassword123!"},
    )
    inv_headers = {"Authorization": f"Bearer {inv_login.json()['access_token']}", "X-Business-Id": biz_id}

    # Create 3 vehicles (v1 available, v2 available, v3 sold)
    v1 = (
        await client.post(
            "/api/v1/vehicles",
            headers=owner_headers,
            json={
                "branch_id": branch_id,
                "category": "scooter",
                "condition_type": "used",
                "brand": "TVS",
                "model": "Jupiter",
                "manufacturing_year": 2023,
                "registration_number": "TN58AA1111",
                "colour": "White",
                "odometer_reading_km": 9000,
                "purchase_price_paise": 5200000,
                "selling_price_paise": 6400000,
                "availability_status": "available",
            },
        )
    ).json()

    v2 = (
        await client.post(
            "/api/v1/vehicles",
            headers=owner_headers,
            json={
                "branch_id": branch_id,
                "category": "motorcycle",
                "condition_type": "used",
                "brand": "Bajaj",
                "model": "Pulsar 150",
                "manufacturing_year": 2022,
                "registration_number": "TN58BB2222",
                "colour": "Red",
                "odometer_reading_km": 15000,
                "purchase_price_paise": 6500000,
                "selling_price_paise": 8000000,
                "availability_status": "available",
            },
        )
    ).json()

    v3_sold = (
        await client.post(
            "/api/v1/vehicles",
            headers=owner_headers,
            json={
                "branch_id": branch_id,
                "category": "scooter",
                "condition_type": "new",
                "brand": "Suzuki",
                "model": "Access 125",
                "manufacturing_year": 2026,
                "colour": "Blue",
                "selling_price_paise": 9500000,
                "availability_status": "sold",
            },
        )
    ).json()

    # 1. Export CSV and XLSX + Templates
    csv_export = await client.get("/api/v1/inventory-audit/export?file_format=csv", headers=inv_headers)
    assert csv_export.status_code == 200
    assert v1["vehicle_code"] in csv_export.text

    xlsx_export = await client.get("/api/v1/inventory-audit/export?file_format=xlsx", headers=inv_headers)
    assert xlsx_export.status_code == 200
    assert xlsx_export.content[:2] == b"PK"  # ZIP/XLSX magic header

    tpl_xlsx = await client.get("/api/v1/inventory-audit/template?file_format=xlsx", headers=inv_headers)
    assert tpl_xlsx.status_code == 200
    assert tpl_xlsx.content[:2] == b"PK"

    # 2. Build a CSV import testing valid non-sensitive, sensitive, duplicate, forbidden, and sold vehicle
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(
        [
            "vehicle_code",
            "registration_number",
            "odometer_reading_km",
            "colour",
            "selling_price_inr",
            "availability_status",
            "payment_status",
        ]
    )
    # Row 2: v1 valid non-sensitive (colour/odometer) + sensitive (selling_price_inr)
    writer.writerow([v1["vehicle_code"], "TN58AA1111", "9500", "Silver", "66000", "available", ""])
    # Row 3: Duplicate v1 vehicle_code -> should be flagged as error
    writer.writerow([v1["vehicle_code"], "TN58AA1111", "9600", "Black", "", "", ""])
    # Row 4: v2 tries to set registration colliding with v1 -> should be flagged as error
    writer.writerow([v2["vehicle_code"], "TN58AA1111", "15200", "", "", "", ""])
    # Row 5: v2 tries to touch forbidden payment_status column -> should be flagged as error
    writer.writerow([v2["vehicle_code"], "TN58BB2222", "", "", "", "", "paid"])
    # Row 6: v3_sold is sold -> locked against bulk import modification
    writer.writerow([v3_sold["vehicle_code"], "", "100", "Green", "", "", ""])

    preview_res = await client.post(
        "/api/v1/inventory-audit/imports/preview",
        headers=inv_headers,
        files={"file": ("audit_batch.csv", csv_buf.getvalue().encode("utf-8"), "text/csv")},
    )
    assert preview_res.status_code == 201, preview_res.text
    batch = preview_res.json()
    batch_id = batch["id"]
    assert batch["total_rows"] == 5
    assert batch["valid_rows_count"] == 1
    assert batch["error_rows_count"] == 4
    assert batch["sensitive_rows_count"] == 1
    assert batch["preview_rows"][0]["old_values"]["colour"] == "White"
    assert batch["preview_rows"][0]["new_values"]["colour"] == "Silver"

    error_codes = {e["error_code"] for e in batch["errors"]}
    assert {
        "duplicate_vehicle_in_file",
        "duplicate_registration_in_file",
        "forbidden_fields",
        "locked_sale_vehicle",
    }.issubset(error_codes)

    # Download CSV error report
    err_csv = await client.get(
        f"/api/v1/inventory-audit/imports/{batch_id}/errors?file_format=csv",
        headers=inv_headers,
    )
    assert err_csv.status_code == 200
    assert "duplicate_vehicle_in_file" in err_csv.text

    # 3. Confirm with allow_partial=False fails due to errors
    strict_confirm = await client.post(
        f"/api/v1/inventory-audit/imports/{batch_id}/confirm",
        headers=inv_headers,
        json={"allow_partial": False, "reason": "Strict test"},
    )
    assert strict_confirm.status_code == 400

    # Confirm with allow_partial=True + Idempotency-Key applies non-sensitive colour/odometer,
    # while holding selling_price_paise in pending approval_requests!
    confirm_res = await client.post(
        f"/api/v1/inventory-audit/imports/{batch_id}/confirm",
        headers={**inv_headers, "Idempotency-Key": "batch-key-1"},
        json={"allow_partial": True, "reason": "Monthly yard audit"},
    )
    assert confirm_res.status_code == 200
    confirmed = confirm_res.json()
    assert confirmed["status"] == "pending_approval"
    assert confirmed["applied_rows_count"] == 1
    assert confirmed["approval_request_id"]

    # Idempotent replay returns same result without double applying
    replay_confirm = await client.post(
        f"/api/v1/inventory-audit/imports/{batch_id}/confirm",
        headers={**inv_headers, "Idempotency-Key": "batch-key-1"},
        json={"allow_partial": True, "reason": "Monthly yard audit"},
    )
    assert replay_confirm.status_code == 200

    # Verify v1 has Silver & 9500 km, but selling_price is STILL 6400000 until Owner approves!
    v1_mid = (await client.get(f"/api/v1/vehicles/{v1['id']}", headers=owner_headers)).json()
    assert v1_mid["colour"] == "Silver"
    assert v1_mid["odometer_reading_km"] == 9500
    assert v1_mid["selling_price_paise"] == 6400000

    # Inventory Manager CANNOT approve sensitive changes (403)
    inv_approve = await client.post(
        f"/api/v1/inventory-audit/approvals/{confirmed['approval_request_id']}/review",
        headers=inv_headers,
        json={"decision": "approved"},
    )
    assert inv_approve.status_code == 403

    # Owner approves sensitive price change -> selling_price updates to 6600000
    owner_approve = await client.post(
        f"/api/v1/inventory-audit/approvals/{confirmed['approval_request_id']}/review",
        headers=owner_headers,
        json={"decision": "approved", "review_notes": "Price revision approved"},
    )
    assert owner_approve.status_code == 200
    assert owner_approve.json()["status"] == "approved"

    v1_final = (await client.get(f"/api/v1/vehicles/{v1['id']}", headers=owner_headers)).json()
    assert v1_final["selling_price_paise"] == 6600000

    # 4. Physical Audit Session + Discrepancy Record + Immutable Activity Logs + Dashboard
    sess = (
        await client.post(
            "/api/v1/inventory-audit/sessions",
            headers=inv_headers,
            json={"title": "Dec Yard Audit", "branch_id": branch_id},
        )
    ).json()
    rec_res = await client.post(
        f"/api/v1/inventory-audit/sessions/{sess['id']}/records",
        headers=inv_headers,
        json={
            "vehicle_id": v2["id"],
            "audit_status": "discrepancy",
            "discrepancy_fields": ["odometer_reading_km"],
            "observed_odometer_km": 17800,
            "notes": "Cluster shows 17800 km vs 15000 km recorded",
        },
    )
    assert rec_res.status_code == 201
    await client.post(f"/api/v1/inventory-audit/sessions/{sess['id']}/complete", headers=inv_headers)

    logs = await client.get(f"/api/v1/inventory-audit/activity-logs?vehicle_id={v1['id']}", headers=owner_headers)
    assert logs.status_code == 200
    assert len(logs.json()) >= 2  # bulk_import_update + bulk_import_sensitive_approved

    dash = await client.get("/api/v1/inventory-audit/dashboard", headers=owner_headers)
    assert dash.status_code == 200
    d = dash.json()
    assert d["total_vehicles_audited"] >= 1
    assert d["vehicles_with_discrepancies"] >= 1
    assert d["pending_approvals"] == 0
    assert len(d["branch_performance"]) == 1
