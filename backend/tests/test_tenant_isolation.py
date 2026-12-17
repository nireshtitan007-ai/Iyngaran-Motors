import pytest
from httpx import AsyncClient


async def _register_and_onboard(
    client: AsyncClient, email: str, biz_name: str, slug: str
) -> tuple[str, str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": f"Owner {biz_name}",
            "email": email,
            "password": "SecurePassword123!",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    onboard = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": biz_name,
            "slug": slug,
            "business_type": "used_dealer",
            "contact_phone": "9876500001",
            "contact_email": email,
            "address": {
                "line1": "12 Anna Salai",
                "city": "Chennai",
                "state": "Tamil Nadu",
                "pincode": "600002",
            },
        },
    )
    assert onboard.status_code == 201, onboard.text
    biz_id = onboard.json()["business"]["id"]
    hq_branch_id = onboard.json()["hq_branch"]["id"]
    return token, biz_id, hq_branch_id


@pytest.mark.asyncio
async def test_strict_tenant_isolation_between_businesses(client: AsyncClient) -> None:
    token_a, biz_a_id, branch_a_id = await _register_and_onboard(
        client, "owner.a@motors.in", "Alpha Bikes", "alpha-bikes"
    )
    token_b, biz_b_id, _ = await _register_and_onboard(
        client, "owner.b@motors.in", "Beta Motors", "beta-motors"
    )

    # Missing X-Business-Id header is rejected
    no_header = await client.get(
        "/api/v1/businesses/current",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert no_header.status_code == 403

    # Owner A cannot access Business B via X-Business-Id spoofing
    cross_biz = await client.get(
        "/api/v1/businesses/current",
        headers={"Authorization": f"Bearer {token_a}", "X-Business-Id": biz_b_id},
    )
    assert cross_biz.status_code == 403

    # Owner B cannot list Business A's branches or audit logs
    cross_branches = await client.get(
        "/api/v1/branches",
        headers={"Authorization": f"Bearer {token_b}", "X-Business-Id": biz_a_id},
    )
    assert cross_branches.status_code == 403

    # Owner B cannot modify Business A's branch even with their own X-Business-Id + Business A's branch_id
    cross_branch_patch = await client.patch(
        f"/api/v1/branches/{branch_a_id}",
        headers={"Authorization": f"Bearer {token_b}", "X-Business-Id": biz_b_id},
        json={"name": "Hijacked Branch"},
    )
    assert cross_branch_patch.status_code == 404

    # Owner A CAN access their own business and branches
    own_branches = await client.get(
        "/api/v1/branches",
        headers={"Authorization": f"Bearer {token_a}", "X-Business-Id": biz_a_id},
    )
    assert own_branches.status_code == 200
    assert len(own_branches.json()) == 1
    assert own_branches.json()[0]["code"] == "HQ"
