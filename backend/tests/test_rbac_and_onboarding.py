import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_onboarding_rbac_branch_scoping_and_audit_logs(client: AsyncClient) -> None:
    # 1. Owner registers & onboards business
    owner_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Murugan Owner",
            "email": "murugan@iyngaran.in",
            "password": "OwnerPassword123!",
        },
    )
    owner_token = owner_reg.json()["access_token"]

    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Sri Murugan Two Wheelers",
            "business_type": "multi_brand",
            "contact_phone": "9444012345",
            "contact_email": "murugan@iyngaran.in",
            "address": {
                "line1": "45 GST Road",
                "city": "Madurai",
                "state": "Tamil Nadu",
                "pincode": "625001",
            },
        },
    )
    assert onboard.status_code == 201
    biz_id = onboard.json()["business"]["id"]
    hq_branch_id = onboard.json()["hq_branch"]["id"]
    assert onboard.json()["business"]["slug"] == "sri-murugan-two-wheelers"

    # 2. Verify all 8 business roles are seeded
    roles_res = await client.get(
        "/api/v1/rbac/roles",
        headers={"Authorization": f"Bearer {owner_token}", "X-Business-Id": biz_id},
    )
    assert roles_res.status_code == 200
    role_keys = {r["key"] for r in roles_res.json()}
    assert role_keys == {
        "business_owner",
        "branch_manager",
        "sales_manager",
        "sales_executive",
        "inventory_manager",
        "vehicle_inspector",
        "accountant",
        "service_staff",
    }

    # 3. Create a second branch
    branch2_res = await client.post(
        "/api/v1/branches",
        headers={"Authorization": f"Bearer {owner_token}", "X-Business-Id": biz_id},
        json={
            "name": "Madurai South Yard",
            "code": "MDU2",
            "phone": "9444099999",
            "address": {
                "line1": "10 Bypass Road",
                "city": "Madurai",
                "state": "Tamil Nadu",
                "pincode": "625010",
            },
        },
    )
    assert branch2_res.status_code == 201
    branch2_id = branch2_res.json()["id"]

    # 4. Owner adds a Vehicle Inspector scoped only to HQ branch
    add_inspector = await client.post(
        "/api/v1/rbac/members",
        headers={"Authorization": f"Bearer {owner_token}", "X-Business-Id": biz_id},
        json={
            "email": "inspector@iyngaran.in",
            "full_name": "Selvam Inspector",
            "role_key": "vehicle_inspector",
            "branch_ids": [hq_branch_id],
            "temporary_password": "InspectorPassword123!",
        },
    )
    assert add_inspector.status_code == 201, add_inspector.text

    # 5. Inspector logs in
    insp_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "inspector@iyngaran.in", "password": "InspectorPassword123!"},
    )
    assert insp_login.status_code == 200
    insp_token = insp_login.json()["access_token"]

    # Inspector sees ONLY their assigned HQ branch, NOT MDU2
    insp_branches = await client.get(
        "/api/v1/branches",
        headers={"Authorization": f"Bearer {insp_token}", "X-Business-Id": biz_id},
    )
    assert insp_branches.status_code == 200
    assert [b["id"] for b in insp_branches.json()] == [hq_branch_id]
    assert branch2_id not in [b["id"] for b in insp_branches.json()]

    # Inspector CANNOT access audit logs, create branches, or add team members
    assert (
        await client.get(
            "/api/v1/audit-logs",
            headers={"Authorization": f"Bearer {insp_token}", "X-Business-Id": biz_id},
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/rbac/members",
            headers={"Authorization": f"Bearer {insp_token}", "X-Business-Id": biz_id},
            json={
                "email": "hacker@iyngaran.in",
                "full_name": "Rogue",
                "role_key": "business_owner",
                "temporary_password": "Password123!",
            },
        )
    ).status_code == 403

    # 6. Owner CAN inspect audit logs showing onboarding, branch creation, and member addition
    audit_res = await client.get(
        "/api/v1/audit-logs",
        headers={"Authorization": f"Bearer {owner_token}", "X-Business-Id": biz_id},
    )
    assert audit_res.status_code == 200
    actions = {a["action"] for a in audit_res.json()}
    assert {"business.onboarded", "branch.created", "member.added"}.issubset(actions)
