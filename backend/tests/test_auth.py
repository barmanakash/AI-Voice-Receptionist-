"""Authentication tests: register, login, /me, refresh rotation, logout."""
from tests.helpers import auth_header, login_user, register_user


async def test_register_and_me(client):
    tokens = await register_user(client, "owner@acme.com")
    assert tokens["token_type"] == "bearer"

    resp = await client.get("/auth/me", headers=auth_header(tokens))
    assert resp.status_code == 200
    body = resp.json()
    assert body["user"]["email"] == "owner@acme.com"
    assert body["organization"]["name"] == "Acme Clinic"
    assert body["role"] == "business_owner"
    assert "billing:manage" in body["permissions"]


async def test_duplicate_email_rejected(client):
    await register_user(client, "owner@acme.com")
    resp = await client.post(
        "/auth/register",
        json={
            "email": "OWNER@acme.com",  # case-insensitive duplicate
            "password": "Password123",
            "full_name": "Other",
            "business_name": "Other Biz",
        },
    )
    assert resp.status_code == 409


async def test_weak_password_rejected(client):
    resp = await client.post(
        "/auth/register",
        json={
            "email": "a@b.com",
            "password": "short",
            "full_name": "A",
            "business_name": "B",
        },
    )
    assert resp.status_code == 422


async def test_login_success_and_failure(client):
    await register_user(client, "owner@acme.com")
    tokens = await login_user(client, "owner@acme.com")
    assert tokens["access_token"]

    bad = await client.post(
        "/auth/login", json={"email": "owner@acme.com", "password": "WrongPassword"}
    )
    assert bad.status_code == 401

    unknown = await client.post(
        "/auth/login", json={"email": "nobody@acme.com", "password": "Password123"}
    )
    assert unknown.status_code == 401
    # Same message for wrong password and unknown email (no user enumeration).
    assert bad.json()["detail"] == unknown.json()["detail"]


async def test_password_is_not_stored_in_plain_text(client, db):
    await register_user(client, "owner@acme.com")
    user = await db.users.find_one({"email": "owner@acme.com"})
    assert user["password_hash"].startswith("$argon2")
    assert "Password123" not in user["password_hash"]


async def test_protected_route_requires_token(client):
    assert (await client.get("/auth/me")).status_code == 401
    bad = await client.get("/auth/me", headers={"Authorization": "Bearer not-a-token"})
    assert bad.status_code == 401


async def test_refresh_rotation_and_reuse_detection(client):
    tokens = await register_user(client, "owner@acme.com")
    old_refresh = tokens["refresh_token"]

    resp = await client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert resp.status_code == 200
    new_tokens = resp.json()
    assert new_tokens["refresh_token"] != old_refresh

    # Re-using the old (already rotated) token is rejected...
    reuse = await client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert reuse.status_code == 401

    # ...and it also revokes the newer token (theft response).
    after = await client.post(
        "/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert after.status_code == 401


async def test_logout_revokes_refresh_token(client):
    tokens = await register_user(client, "owner@acme.com")
    out = await client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert out.status_code == 204
    resp = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 401
