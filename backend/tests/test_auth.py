import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_login_refresh_rotation_and_reuse_revocation(client: AsyncClient) -> None:
    # 1. Register user
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Karthik Owner",
            "email": "Karthik@Iyngaran.in",
            "mobile_number": "9876543210",
            "password": "StrongPassword123!",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    reg_data = reg_res.json()
    assert reg_data["user"]["email"] == "karthik@iyngaran.in"
    assert reg_data["user"]["mobile_number"] == "+919876543210"
    assert "password_hash" not in reg_data["user"]
    assert reg_data["access_token"]
    assert reg_data["refresh_token"]

    # 2. Duplicate registration fails with 409
    dup_res = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Duplicate",
            "email": "karthik@iyngaran.in",
            "password": "StrongPassword123!",
        },
    )
    assert dup_res.status_code == 409

    # 3. Wrong password returns 401
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "karthik@iyngaran.in", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # 4. Successful login issues fresh tokens
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "karthik@iyngaran.in", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    token_pair_1 = login_res.json()

    # 5. Refresh token rotation works and invalidates old token
    ref_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": token_pair_1["refresh_token"]},
    )
    assert ref_res.status_code == 200
    token_pair_2 = ref_res.json()
    assert token_pair_2["refresh_token"] != token_pair_1["refresh_token"]

    # 6. Replaying rotated token_pair_1 revokes the entire session family!
    replay_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": token_pair_1["refresh_token"]},
    )
    assert replay_res.status_code == 401

    # Even token_pair_2 in the same compromised family must now fail!
    revoked_family_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": token_pair_2["refresh_token"]},
    )
    assert revoked_family_res.status_code == 401

    # 7. /auth/me requires valid bearer token
    unauth_me = await client.get("/api/v1/auth/me")
    assert unauth_me.status_code == 401

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_pair_2['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "karthik@iyngaran.in"
    assert me_res.json()["memberships"] == []
