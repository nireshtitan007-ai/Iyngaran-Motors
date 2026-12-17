import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_public_catalogue_offline_sync_conflict_notifications_and_ai_review(
    client: AsyncClient,
) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Cat Owner", "email": "cat.owner@iyngaran.in", "password": "Password123!"},
    )
    token = reg.json()["access_token"]
    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Sri Amman Bikes",
            "slug": "sri-amman-bikes",
            "business_type": "used_dealer",
            "contact_phone": "9876543210",
            "contact_email": "cat.owner@iyngaran.in",
            "address": {"line1": "11 Main St", "city": "Coimbatore", "state": "TN", "pincode": "641001"},
        },
    )
    biz_id = onboard.json()["business"]["id"]
    branch_id = onboard.json()["hq_branch"]["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Business-Id": biz_id}

    # 1. Public catalogue disabled initially -> 404
    assert (await client.get("/api/v1/public/catalogue/sri-amman-bikes")).status_code == 404

    # Enable public catalogue
    await client.patch(
        "/api/v1/businesses/current",
        headers=headers,
        json={"public_catalogue_enabled": True},
    )

    # Create 2 vehicles: 1 approved+available, 1 unapproved
    v_pub = (
        await client.post(
            "/api/v1/vehicles",
            headers=headers,
            json={
                "branch_id": branch_id,
                "category": "scooter",
                "condition_type": "used",
                "brand": "Honda",
                "model": "Dio",
                "manufacturing_year": 2024,
                "colour": "Red",
                "purchase_price_paise": 5500000,
                "selling_price_paise": 6800000,
                "availability_status": "available",
                "public_catalogue_approved": True,
            },
        )
    ).json()
    await client.post(
        "/api/v1/vehicles",
        headers=headers,
        json={
            "branch_id": branch_id,
            "category": "motorcycle",
            "condition_type": "used",
            "brand": "KTM",
            "model": "Duke 200",
            "manufacturing_year": 2023,
            "colour": "Orange",
            "selling_price_paise": 16000000,
            "availability_status": "available",
            "public_catalogue_approved": False,
        },
    )

    # Public catalogue returns ONLY the approved vehicle & no private purchase_price
    cat_res = await client.get("/api/v1/public/catalogue/sri-amman-bikes")
    assert cat_res.status_code == 200
    assert len(cat_res.json()["vehicles"]) == 1
    assert cat_res.json()["vehicles"][0]["model"] == "Dio"
    assert "purchase_price_paise" not in cat_res.json()["vehicles"][0]

    # Public enquiry creates a CRM lead & notification
    enq = await client.post(
        "/api/v1/public/catalogue/sri-amman-bikes/enquiries",
        json={
            "name": "Sathish",
            "mobile_number": "9988776655",
            "interested_vehicle_id": v_pub["id"],
            "notes": "Want to inspect tomorrow",
        },
    )
    assert enq.status_code == 201

    leads = (await client.get("/api/v1/crm/leads", headers=headers)).json()
    assert len(leads) == 1
    assert leads[0]["lead_source"] == "digital_catalogue"

    notifs = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert len(notifs) == 1
    assert notifs[0]["is_read"] is False
    read_res = await client.patch(
        f"/api/v1/notifications/{notifs[0]['id']}/read", headers=headers
    )
    assert read_res.status_code == 200
    assert read_res.json()["is_read"] is True

    # 2. Offline Sync Batch & Version Conflict Detection
    # Update vehicle online so version becomes 2
    await client.patch(
        f"/api/v1/vehicles/{v_pub['id']}",
        headers=headers,
        json={"colour": "Sports Red", "expected_version": 1},
    )

    # Mobile sends stale base_version=1 -> must return conflict, NOT overwrite Sports Red!
    sync_res = await client.post(
        "/api/v1/sync/batch",
        headers=headers,
        json={
            "mutations": [
                {
                    "mutation_id": "mob-mut-1",
                    "operation": "vehicle.update",
                    "entity_id": v_pub["id"],
                    "base_version": 1,
                    "payload": {"colour": "Old Offline Colour"},
                },
                {
                    "mutation_id": "mob-mut-2",
                    "operation": "customer.create",
                    "payload": {
                        "branch_id": branch_id,
                        "name": "Offline Customer",
                        "mobile_number": "9123456789",
                    },
                },
            ]
        },
    )
    assert sync_res.status_code == 200
    results = sync_res.json()
    assert results[0]["status"] == "conflict"
    assert results[0]["server_version"] == 2
    assert results[0]["server_snapshot"]["colour"] == "Sports Red"
    assert results[1]["status"] == "applied"

    # 3. Phase 6 AI Draft Human-Review Queue
    draft = (
        await client.post(
            "/api/v1/ai/drafts",
            headers=headers,
            json={
                "draft_type": "rc_ocr",
                "proposed_fields": {"registration_number": "TN38AB1234"},
            },
        )
    ).json()
    assert draft["review_status"] == "pending_review"
    reviewed = (
        await client.post(
            f"/api/v1/ai/drafts/{draft['id']}/review",
            headers=headers,
            json={"decision": "approved"},
        )
    ).json()
    assert reviewed["review_status"] == "approved"
