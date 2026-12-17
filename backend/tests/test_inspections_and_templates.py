import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_customizable_templates_inspections_history_and_pdf_report(client: AsyncClient) -> None:
    # Setup business + inspector
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Owner", "email": "insp.owner@iyngaran.in", "password": "Password123!"},
    )
    owner_token = reg.json()["access_token"]
    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Insp Motors",
            "business_type": "used_dealer",
            "contact_phone": "9876543210",
            "contact_email": "insp.owner@iyngaran.in",
            "address": {"line1": "1 Rd", "city": "Chennai", "state": "TN", "pincode": "600001"},
        },
    )
    biz_id = onboard.json()["business"]["id"]
    branch_id = onboard.json()["hq_branch"]["id"]
    owner_headers = {"Authorization": f"Bearer {owner_token}", "X-Business-Id": biz_id}

    await client.post(
        "/api/v1/rbac/members",
        headers=owner_headers,
        json={
            "email": "tech@iyngaran.in",
            "full_name": "Ravi Inspector",
            "role_key": "vehicle_inspector",
            "branch_ids": [branch_id],
            "temporary_password": "TechPassword123!",
        },
    )
    tech_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "tech@iyngaran.in", "password": "TechPassword123!"},
    )
    tech_headers = {"Authorization": f"Bearer {tech_login.json()['access_token']}", "X-Business-Id": biz_id}
    tech_id = tech_login.json()["user"]["id"]

    # Create used vehicle
    veh = await client.post(
        "/api/v1/vehicles",
        headers=owner_headers,
        json={
            "branch_id": branch_id,
            "category": "motorcycle",
            "condition_type": "used",
            "brand": "Royal Enfield",
            "model": "Classic 350",
            "manufacturing_year": 2021,
            "registration_number": "TN10XY4567",
            "colour": "Signals Marsh Grey",
            "odometer_reading_km": 18200,
            "selling_price_paise": 15500000,
        },
    )
    vehicle_id = veh.json()["id"]

    # 1. Default templates include 12 categories for used vehicles
    templates = await client.get("/api/v1/inspections/templates", headers=owner_headers)
    assert templates.status_code == 200
    used_tpl = next(t for t in templates.json() if t["condition_type"] == "used")
    assert len(used_tpl["categories"]) == 12

    # Inspector CANNOT create/modify templates (403)
    forbidden_tpl = await client.post(
        "/api/v1/inspections/templates",
        headers=tech_headers,
        json={
            "name": "Unauthorized Template",
            "condition_type": "used",
            "categories": [{"category_key": "engine", "label": "Engine"}],
        },
    )
    assert forbidden_tpl.status_code == 403

    # Owner CAN create a custom template
    custom_tpl = await client.post(
        "/api/v1/inspections/templates",
        headers=owner_headers,
        json={
            "name": "Royal Enfield 350 Detailed Checklist",
            "condition_type": "used",
            "is_default": True,
            "categories": used_tpl["categories"],
        },
    )
    assert custom_tpl.status_code == 201

    # 2. Assign inspection to inspector
    insp_create = await client.post(
        "/api/v1/inspections",
        headers=owner_headers,
        json={"vehicle_id": vehicle_id, "inspector_user_id": tech_id},
    )
    assert insp_create.status_code == 201
    insp_id = insp_create.json()["id"]

    # Upload inspection photo evidence
    img_res = await client.post(
        f"/api/v1/vehicles/{vehicle_id}/images",
        headers=tech_headers,
        data={"context": "inspection_evidence", "inspection_id": insp_id, "inspection_category": "tyres"},
        files={"file": ("tyre.jpg", b"\xff\xd8\xff\xe0fake-jpeg-data", "image/jpeg")},
    )
    assert img_res.status_code == 201
    img_id = img_res.json()["id"]

    # 3. Inspector fills checklist with Good/Fair/Poor/Not Applicable + provenance
    cats = insp_create.json()["categories"]
    cats[0]["rating"] = "good"
    cats[0]["source_type"] = "observed"
    cats[0]["comments"] = "Smooth idle, no oil seepage"
    cats[2]["rating"] = "poor"
    cats[2]["source_type"] = "observed"
    cats[2]["comments"] = "Rear tyre tread below 2mm"
    cats[2]["image_ids"] = [img_id]
    cats[9]["rating"] = "good"
    cats[9]["source_type"] = "independently_verified"
    cats[9]["comments"] = "RC verified against chassis"

    upd = await client.patch(
        f"/api/v1/inspections/{insp_id}",
        headers=tech_headers,
        json={
            "overall_rating": "fair",
            "summary_notes": "Needs rear tyre replacement before showroom sale.",
            "categories": cats,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["discrepancy_count"] == 1

    # Inspector submits & cannot self-approve
    sub = await client.post(f"/api/v1/inspections/{insp_id}/submit", headers=tech_headers)
    assert sub.status_code == 200
    assert sub.json()["approval_status"] == "submitted"

    self_approve = await client.post(
        f"/api/v1/inspections/{insp_id}/review",
        headers=tech_headers,
        json={"decision": "approved"},
    )
    assert self_approve.status_code == 403

    # Owner approves inspection -> vehicle updated
    rev = await client.post(
        f"/api/v1/inspections/{insp_id}/review",
        headers=owner_headers,
        json={"decision": "approved", "approval_notes": "Approved; schedule tyre change"},
    )
    assert rev.status_code == 200
    assert rev.json()["approval_status"] == "approved"

    veh_after = await client.get(f"/api/v1/vehicles/{vehicle_id}", headers=owner_headers)
    assert veh_after.json()["latest_inspection_status"] == "approved"

    # 4. Complete inspection history per vehicle
    hist = await client.get(f"/api/v1/inspections?vehicle_id={vehicle_id}", headers=owner_headers)
    assert hist.status_code == 200
    assert len(hist.json()) == 1

    # 5. Downloadable PDF report
    pdf_res = await client.get(f"/api/v1/inspections/{insp_id}/report.pdf", headers=owner_headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF")
