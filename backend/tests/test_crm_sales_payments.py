import asyncio

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_crm_sales_double_sale_lock_and_payment_reconciliation(client: AsyncClient) -> None:
    # 1. Setup Owner, Sales Executive, Accountant, and Vehicle Inspector
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dealer Owner", "email": "crm.owner@iyngaran.in", "password": "Password123!"},
    )
    owner_token = reg.json()["access_token"]
    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Velan Two Wheelers",
            "business_type": "used_dealer",
            "contact_phone": "9876543210",
            "contact_email": "crm.owner@iyngaran.in",
            "address": {"line1": "20 Mount Rd", "city": "Chennai", "state": "TN", "pincode": "600002"},
        },
    )
    biz_id = onboard.json()["business"]["id"]
    branch_id = onboard.json()["hq_branch"]["id"]
    owner_headers = {"Authorization": f"Bearer {owner_token}", "X-Business-Id": biz_id}

    for email, name, role_key in [
        ("se1@iyngaran.in", "Surya Sales", "sales_executive"),
        ("acc1@iyngaran.in", "Meena Accountant", "accountant"),
        ("insp1@iyngaran.in", "Bala Inspector", "vehicle_inspector"),
    ]:
        r = await client.post(
            "/api/v1/rbac/members",
            headers=owner_headers,
            json={
                "email": email,
                "full_name": name,
                "role_key": role_key,
                "branch_ids": [branch_id],
                "temporary_password": "StaffPassword123!",
            },
        )
        assert r.status_code == 201

    se_token = (await client.post("/api/v1/auth/login", json={"email": "se1@iyngaran.in", "password": "StaffPassword123!"})).json()["access_token"]
    acc_token = (await client.post("/api/v1/auth/login", json={"email": "acc1@iyngaran.in", "password": "StaffPassword123!"})).json()["access_token"]
    insp_token = (await client.post("/api/v1/auth/login", json={"email": "insp1@iyngaran.in", "password": "StaffPassword123!"})).json()["access_token"]

    se_headers = {"Authorization": f"Bearer {se_token}", "X-Business-Id": biz_id}
    acc_headers = {"Authorization": f"Bearer {acc_token}", "X-Business-Id": biz_id}
    insp_headers = {"Authorization": f"Bearer {insp_token}", "X-Business-Id": biz_id}

    # Vehicle Inspector cannot access CRM (403)
    assert (await client.get("/api/v1/crm/customers", headers=insp_headers)).status_code == 403

    # 2. Customer creation + duplicate mobile guard
    c1_res = await client.post(
        "/api/v1/crm/customers",
        headers=se_headers,
        json={
            "branch_id": branch_id,
            "name": "Prakash Kumar",
            "mobile_number": "9876501234",
            "location": {"city": "Chennai"},
        },
    )
    assert c1_res.status_code == 201
    c1_id = c1_res.json()["id"]

    dup_cust = await client.post(
        "/api/v1/crm/customers",
        headers=owner_headers,
        json={"branch_id": branch_id, "name": "Duplicate", "mobile_number": "+91 98765 01234"},
    )
    assert dup_cust.status_code == 409

    # 3. Lead creation + pipeline + interactions
    lead_res = await client.post(
        "/api/v1/crm/leads",
        headers=se_headers,
        json={
            "branch_id": branch_id,
            "customer_id": c1_id,
            "interested_brand": "Honda",
            "interested_model": "CB350",
            "lead_source": "walk_in",
        },
    )
    assert lead_res.status_code == 201
    lead_id = lead_res.json()["id"]

    await client.patch(
        f"/api/v1/crm/leads/{lead_id}",
        headers=se_headers,
        json={"lead_status": "negotiation"},
    )
    inter = await client.post(
        f"/api/v1/crm/leads/{lead_id}/interactions",
        headers=se_headers,
        json={"channel": "showroom_visit", "summary": "Test rode CB350, requested final quote"},
    )
    assert inter.status_code == 200
    assert len(inter.json()["interactions"]) == 1

    # 4. Create available used vehicle with purchase + refurb + other costs
    veh = (
        await client.post(
            "/api/v1/vehicles",
            headers=owner_headers,
            json={
                "branch_id": branch_id,
                "category": "motorcycle",
                "condition_type": "used",
                "brand": "Honda",
                "model": "CB350",
                "manufacturing_year": 2023,
                "registration_number": "TN09ZZ9999",
                "colour": "Matte Green",
                "odometer_reading_km": 6000,
                "purchase_price_paise": 15000000,
                "refurbishment_cost_paise": 500000,
                "other_expense_paise": 100000,
                "selling_price_paise": 18000000,
                "availability_status": "available",
            },
        )
    ).json()
    vehicle_id = veh["id"]

    # 5. Quotation + PDF
    quote_res = await client.post(
        "/api/v1/quotations",
        headers=se_headers,
        json={
            "customer_id": c1_id,
            "vehicle_id": vehicle_id,
            "lead_id": lead_id,
            "quoted_price_paise": 17800000,
            "discount_paise": 300000,
            "additional_charges": [{"label": "RC Transfer", "amount_paise": 150000}],
        },
    )
    assert quote_res.status_code == 201
    assert quote_res.json()["total_quote_paise"] == 17650000
    q_pdf = await client.get(f"/api/v1/quotations/{quote_res.json()['id']}/pdf", headers=se_headers)
    assert q_pdf.status_code == 200
    assert q_pdf.content.startswith(b"%PDF")

    # 6. CONCURRENT DOUBLE-SALE TEST: Two simultaneous POST /sales for the same vehicle
    sale_payload = {
        "customer_id": c1_id,
        "vehicle_id": vehicle_id,
        "lead_id": lead_id,
        "quotation_id": quote_res.json()["id"],
        "negotiated_selling_price_paise": 17500000,
        "sale_status": "confirmed",
    }
    res_1, res_2 = await asyncio.gather(
        client.post("/api/v1/sales", headers=se_headers, json=sale_payload),
        client.post("/api/v1/sales", headers=owner_headers, json=sale_payload),
    )
    codes = sorted([res_1.status_code, res_2.status_code])
    assert codes == [201, 409], f"Expected [201, 409], got {codes}"

    winning_sale = res_1.json() if res_1.status_code == 201 else res_2.json()
    sale_id = winning_sale["id"]

    # Sales Executive cannot see gross_profit_paise, Owner CAN
    owner_sales = (await client.get("/api/v1/sales", headers=owner_headers)).json()
    se_sales = (await client.get("/api/v1/sales", headers=se_headers)).json()
    # 17500000 - (15000000 + 500000 + 100000) = 1900000 paise gross profit
    assert owner_sales[0]["gross_profit_paise"] == 1900000
    assert se_sales[0]["gross_profit_paise"] is None

    # 7. Payment recording & Accountant verification reconciliation
    p1 = await client.post(
        "/api/v1/payments",
        headers={**se_headers, "Idempotency-Key": "pay-1"},
        json={
            "sale_id": sale_id,
            "payment_method": "upi",
            "payment_type": "advance",
            "amount_paise": 7500000,
            "transaction_reference": "UPI123456789",
        },
    )
    assert p1.status_code == 201
    p1_id = p1.json()["id"]
    assert p1.json()["verification_status"] == "pending"

    # Unverified payment must NOT mark sale paid or reduce pending_amount
    sale_mid = (await client.get("/api/v1/sales", headers=owner_headers)).json()[0]
    assert sale_mid["payment_status"] == "unpaid"
    assert sale_mid["verified_paid_paise"] == 0

    # Sales Executive CANNOT verify payment (403)
    assert (
        await client.post(
            f"/api/v1/payments/{p1_id}/verify",
            headers=se_headers,
            json={"decision": "verified"},
        )
    ).status_code == 403

    # Accountant verifies p1 -> partially_paid
    v1 = await client.post(
        f"/api/v1/payments/{p1_id}/verify",
        headers=acc_headers,
        json={"decision": "verified"},
    )
    assert v1.status_code == 200
    sale_part = (await client.get("/api/v1/sales", headers=owner_headers)).json()[0]
    assert sale_part["payment_status"] == "partially_paid"
    assert sale_part["verified_paid_paise"] == 7500000
    assert sale_part["pending_amount_paise"] == 10000000

    # Record & verify remaining 10000000 -> paid
    p2 = (
        await client.post(
            "/api/v1/payments",
            headers=acc_headers,
            json={
                "sale_id": sale_id,
                "payment_method": "bank_transfer",
                "payment_type": "balance",
                "amount_paise": 10000000,
                "transaction_reference": "NEFT998877",
            },
        )
    ).json()
    await client.post(
        f"/api/v1/payments/{p2['id']}/verify",
        headers=acc_headers,
        json={"decision": "verified"},
    )
    sale_paid = (await client.get("/api/v1/sales", headers=owner_headers)).json()[0]
    assert sale_paid["payment_status"] == "paid"
    assert sale_paid["pending_amount_paise"] == 0

    # Download receipt & commercial sale bill PDFs
    rcp_pdf = await client.get(f"/api/v1/payments/{p2['id']}/receipt.pdf", headers=acc_headers)
    assert rcp_pdf.status_code == 200
    assert rcp_pdf.content.startswith(b"%PDF")

    bill_pdf = await client.get(f"/api/v1/sales/{sale_id}/invoice.pdf", headers=owner_headers)
    assert bill_pdf.status_code == 200
    assert bill_pdf.content.startswith(b"%PDF")

    # Sales Executive cannot mark delivered without manager/owner sign-off (403)
    forbidden_deliv = await client.post(
        f"/api/v1/sales/{sale_id}/deliver",
        headers=se_headers,
        json={"odometer_at_delivery_km": 6012, "receiver_name": "Prakash Kumar"},
    )
    assert forbidden_deliv.status_code == 403

    # Owner marks sale delivered
    deliv = await client.post(
        f"/api/v1/sales/{sale_id}/deliver",
        headers=owner_headers,
        json={"odometer_at_delivery_km": 6012, "receiver_name": "Prakash Kumar"},
    )
    assert deliv.status_code == 200
    assert deliv.json()["sale_status"] == "delivered"
