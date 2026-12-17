import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_openapi_and_role_permission_customization(client: AsyncClient) -> None:
    health = await client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    openapi = await client.get("/openapi.json")
    assert openapi.status_code == 200
    assert openapi.json()["info"]["title"] == "Iyngaran Motors API"

    # Register + Onboard
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Anand Owner",
            "email": "anand@iyngaran.in",
            "password": "Password123!",
        },
    )
    token = reg.json()["access_token"]
    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Anand Motors",
            "business_type": "new_dealership",
            "contact_phone": "9876543211",
            "contact_email": "anand@iyngaran.in",
            "address": {
                "line1": "100 OMR",
                "city": "Chennai",
                "state": "Tamil Nadu",
                "pincode": "600097",
            },
        },
    )
    biz_id = onboard.json()["business"]["id"]

    roles = await client.get(
        "/api/v1/rbac/roles",
        headers={"Authorization": f"Bearer {token}", "X-Business-Id": biz_id},
    )
    owner_role = next(r for r in roles.json() if r["key"] == "business_owner")
    sales_exec_role = next(r for r in roles.json() if r["key"] == "sales_executive")

    # Cannot strip protected permissions from business_owner
    bad_patch = await client.patch(
        f"/api/v1/rbac/roles/{owner_role['id']}",
        headers={"Authorization": f"Bearer {token}", "X-Business-Id": biz_id},
        json={"permissions": ["vehicles:read"]},
    )
    assert bad_patch.status_code == 400

    # Can customize sales_executive permissions
    good_patch = await client.patch(
        f"/api/v1/rbac/roles/{sales_exec_role['id']}",
        headers={"Authorization": f"Bearer {token}", "X-Business-Id": biz_id},
        json={"permissions": ["business:read", "vehicles:read", "crm:read_all", "crm:write"]},
    )
    assert good_patch.status_code == 200
    assert "crm:read_all" in good_patch.json()["permissions"]
