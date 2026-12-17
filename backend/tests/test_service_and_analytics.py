from datetime import timedelta

import pytest
from httpx import AsyncClient

from app.shared.bson_types import utc_now


@pytest.mark.asyncio
async def test_service_records_reminders_and_role_scoped_analytics(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Svc Owner", "email": "svc.owner@iyngaran.in", "password": "Password123!"},
    )
    owner_token = reg.json()["access_token"]
    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Kaveri Motors",
            "business_type": "multi_brand",
            "contact_phone": "9876543210",
            "contact_email": "svc.owner@iyngaran.in",
            "address": {"line1": "5 Trichy Rd", "city": "Trichy", "state": "TN", "pincode": "620001"},
        },
    )
    biz_id = onboard.json()["business"]["id"]
    branch_id = onboard.json()["hq_branch"]["id"]
    owner_headers = {"Authorization": f"Bearer {owner_token}", "X-Business-Id": biz_id}

    # Add a Sales Manager (has analytics:read_sales, NOT analytics:read_financial) and Sales Executive (no analytics)
    await client.post(
        "/api/v1/rbac/members",
        headers=owner_headers,
        json={
            "email": "sm@iyngaran.in",
            "full_name": "Vikram Manager",
            "role_key": "sales_manager",
            "branch_ids": [branch_id],
            "temporary_password": "MgrPassword123!",
        },
    )
    await client.post(
        "/api/v1/rbac/members",
        headers=owner_headers,
        json={
            "email": "se@iyngaran.in",
            "full_name": "Deepak Exec",
            "role_key": "sales_executive",
            "branch_ids": [branch_id],
            "temporary_password": "ExecPassword123!",
        },
    )
    sm_token = (await client.post("/api/v1/auth/login", json={"email": "sm@iyngaran.in", "password": "MgrPassword123!"})).json()["access_token"]
    se_token = (await client.post("/api/v1/auth/login", json={"email": "se@iyngaran.in", "password": "ExecPassword123!"})).json()["access_token"]
    sm_headers = {"Authorization": f"Bearer {sm_token}", "X-Business-Id": biz_id}
    se_headers = {"Authorization": f"Bearer {se_token}", "X-Business-Id": biz_id}

    # Create customer + 2 vehicles (1 scooter available, 1 motorcycle sold)
    cust = (
        await client.post(
            "/api/v1/crm/customers",
            headers=owner_headers,
            json={"branch_id": branch_id, "name": "Ramesh", "mobile_number": "9876511111"},
        )
    ).json()

    v1 = (
        await client.post(
            "/api/v1/vehicles",
            headers=owner_headers,
            json={
                "branch_id": branch_id,
                "category": "scooter",
                "condition_type": "new",
                "brand": "TVS",
                "model": "NTorq",
                "manufacturing_year": 2026,
                "colour": "Yellow",
                "purchase_price_paise": 8500000,
                "selling_price_paise": 10000000,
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
                "model": "Dominar 400",
                "manufacturing_year": 2023,
                "registration_number": "TN45AA1234",
                "colour": "Green",
                "odometer_reading_km": 8000,
                "purchase_price_paise": 14000000,
                "refurbishment_cost_paise": 500000,
                "selling_price_paise": 17000000,
                "availability_status": "available",
            },
        )
    ).json()

    await client.post(
        "/api/v1/sales",
        headers=owner_headers,
        json={
            "customer_id": cust["id"],
            "vehicle_id": v2["id"],
            "negotiated_selling_price_paise": 16800000,
            "sale_status": "confirmed",
        },
    )

    # 1. Service job card + reminders
    due_soon = (utc_now() + timedelta(days=10)).date().isoformat()
    srv = await client.post(
        "/api/v1/service/records",
        headers=owner_headers,
        json={
            "branch_id": branch_id,
            "vehicle_id": v2["id"],
            "customer_id": cust["id"],
            "service_type": "periodic",
            "appointment_date": utc_now().date().isoformat(),
            "odometer_km": 8100,
            "work_items": [
                {"description": "Engine Oil & Filter", "parts_cost_paise": 85000, "labour_cost_paise": 35000}
            ],
            "next_service_due_date": due_soon,
            "insurance_expiry_date": due_soon,
        },
    )
    assert srv.status_code == 201
    assert srv.json()["total_cost_paise"] == 120000

    upd_srv = await client.patch(
        f"/api/v1/service/records/{srv.json()['id']}",
        headers=owner_headers,
        json={
            "status": "completed",
            "customer_feedback": {"rating": 5, "comment": "Quick turnaround", "complaint_status": "none"},
        },
    )
    assert upd_srv.status_code == 200
    assert upd_srv.json()["completed_date"] is not None

    reminders = await client.get("/api/v1/service/reminders?days_ahead=30", headers=owner_headers)
    assert reminders.status_code == 200
    assert {r["reminder_type"] for r in reminders.json()} == {"service_due", "insurance_expiry"}

    # 2. Analytics Dashboard & Role Masking
    assert (await client.get("/api/v1/analytics/dashboard", headers=se_headers)).status_code == 403

    sm_dash = await client.get("/api/v1/analytics/dashboard", headers=sm_headers)
    assert sm_dash.status_code == 200
    assert sm_dash.json()["gross_profit_paise"] is None  # Masked for Sales Manager

    owner_dash = await client.get("/api/v1/analytics/dashboard", headers=owner_headers)
    assert owner_dash.status_code == 200
    d = owner_dash.json()
    assert d["total_vehicles"] == 2
    assert d["available_vehicles"] == 1
    assert d["sold_vehicles"] == 1
    assert d["new_inventory_count"] == 1
    assert d["used_inventory_count"] == 1
    assert d["revenue_paise"] == 16800000
    assert d["gross_profit_paise"] == 2300000  # 16800000 - (14000000 + 500000)
    assert d["pending_payments_paise"] == 16800000

    # Category filter
    scooter_dash = (
        await client.get("/api/v1/analytics/dashboard?category=scooter", headers=owner_headers)
    ).json()
    assert scooter_dash["total_vehicles"] == 1
    assert scooter_dash["revenue_paise"] == 0
