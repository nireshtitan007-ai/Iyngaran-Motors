import pytest
from httpx import AsyncClient


async def _setup_business(client: AsyncClient, email: str, name: str) -> tuple[str, str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": "Password123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": name,
            "business_type": "multi_brand",
            "contact_phone": "9876543210",
            "contact_email": email,
            "address": {"line1": "10 Main Rd", "city": "Chennai", "state": "TN", "pincode": "600001"},
        },
    )
    assert onboard.status_code == 201
    return token, onboard.json()["business"]["id"], onboard.json()["hq_branch"]["id"]


@pytest.mark.asyncio
async def test_vehicles_duplicate_guard_cost_masking_uploads_and_inventory(client: AsyncClient) -> None:
    token_a, biz_a, branch_a = await _setup_business(client, "veh.a@iyngaran.in", "A Motors")
    token_b, biz_b, branch_b = await _setup_business(client, "veh.b@iyngaran.in", "B Motors")

    headers_a = {"Authorization": f"Bearer {token_a}", "X-Business-Id": biz_a}
    headers_b = {"Authorization": f"Bearer {token_b}", "X-Business-Id": biz_b}

    # 1. Two new vehicles WITHOUT registration numbers save cleanly without collision
    for idx in range(2):
        res = await client.post(
            "/api/v1/vehicles",
            headers=headers_a,
            json={
                "branch_id": branch_a,
                "category": "scooter",
                "condition_type": "new",
                "brand": "Honda",
                "model": "Activa 6G",
                "manufacturing_year": 2026,
                "colour": "Pearl White",
                "purchase_price_paise": 7000000,
                "selling_price_paise": 8200000,
            },
        )
        assert res.status_code == 201, res.text
        assert res.json()["registration_number"] is None
        assert res.json()["availability_status"] == "available"

    # 2. Used vehicle with registration + chassis
    used_res = await client.post(
        "/api/v1/vehicles",
        headers=headers_a,
        json={
            "branch_id": branch_a,
            "category": "motorcycle",
            "condition_type": "used",
            "brand": "Yamaha",
            "model": "FZ-S",
            "manufacturing_year": 2022,
            "registration_number": "TN 09 AB 1234",
            "chassis_number": "ME1RG6612N000001",
            "engine_number": "G3N4E000001",
            "colour": "Matte Blue",
            "odometer_reading_km": 14500,
            "purchase_price_paise": 7500000,
            "selling_price_paise": 9200000,
        },
    )
    assert used_res.status_code == 201
    used_id = used_res.json()["id"]
    assert used_res.json()["availability_status"] == "pending_inspection"

    # 3. Business-scoped duplicate detection catches normalized reg/chassis/engine
    dup_reg = await client.post(
        "/api/v1/vehicles",
        headers=headers_a,
        json={
            "branch_id": branch_a,
            "category": "motorcycle",
            "condition_type": "used",
            "brand": "Yamaha",
            "model": "FZ-S",
            "manufacturing_year": 2022,
            "registration_number": "tn09ab1234",
            "colour": "Black",
            "selling_price_paise": 9000000,
        },
    )
    assert dup_reg.status_code == 409

    # Business B can add the same registration number without cross-tenant collision
    other_biz_res = await client.post(
        "/api/v1/vehicles",
        headers=headers_b,
        json={
            "branch_id": branch_b,
            "category": "motorcycle",
            "condition_type": "used",
            "brand": "Yamaha",
            "model": "FZ-S",
            "manufacturing_year": 2022,
            "registration_number": "TN09AB1234",
            "colour": "Black",
            "selling_price_paise": 9000000,
        },
    )
    assert other_biz_res.status_code == 201

    # 4. Add a Sales Executive and verify purchase_price_paise is masked
    add_se = await client.post(
        "/api/v1/rbac/members",
        headers=headers_a,
        json={
            "email": "sales@iyngaran.in",
            "full_name": "Arun Sales",
            "role_key": "sales_executive",
            "branch_ids": [branch_a],
            "temporary_password": "SalesPassword123!",
        },
    )
    assert add_se.status_code == 201
    se_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "sales@iyngaran.in", "password": "SalesPassword123!"},
    )
    se_headers = {"Authorization": f"Bearer {se_login.json()['access_token']}", "X-Business-Id": biz_a}
    se_get = await client.get(f"/api/v1/vehicles/{used_id}", headers=se_headers)
    assert se_get.status_code == 200
    assert se_get.json()["purchase_price_paise"] is None
    assert se_get.json()["selling_price_paise"] == 9200000

    # 5. Private document upload & signed URL verification
    doc_up = await client.post(
        f"/api/v1/vehicles/{used_id}/documents",
        headers=headers_a,
        data={"document_type": "rc", "title": "Original RC"},
        files={"file": ("rc.pdf", b"%PDF-1.4 fake rc content", "application/pdf")},
    )
    assert doc_up.status_code == 201
    signed_url = doc_up.json()["signed_url"]
    assert signed_url.startswith("/api/v1/storage/local-download")

    # Tampered signature fails 401
    tampered = await client.get(signed_url + "tamper")
    assert tampered.status_code == 401

    # Valid signed URL returns private document bytes
    valid_dl = await client.get(signed_url)
    assert valid_dl.status_code == 200
    assert valid_dl.content.startswith(b"%PDF-1.4")

    # 6. Inventory state transitions + history + invalid transition rejection
    bad_trans = await client.post(
        f"/api/v1/inventory/{used_id}/transition",
        headers=headers_a,
        json={"to_status": "delivered", "reason": "Skip steps"},
    )
    assert bad_trans.status_code == 400

    t1 = await client.post(
        f"/api/v1/inventory/{used_id}/transition",
        headers=headers_a,
        json={"to_status": "under_preparation", "reason": "Sent to wash & polish"},
    )
    assert t1.status_code == 200
    assert t1.json()["availability_status"] == "under_preparation"

    t2 = await client.post(
        f"/api/v1/inventory/{used_id}/transition",
        headers=headers_a,
        json={"to_status": "available", "reason": "Ready for showroom floor"},
    )
    assert t2.status_code == 200

    hist = await client.get(f"/api/v1/inventory/{used_id}/history", headers=headers_a)
    assert hist.status_code == 200
    assert len(hist.json()) == 3
    assert hist.json()[0]["to_status"] == "available"
