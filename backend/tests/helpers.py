"""Small helpers shared by the test files."""


async def register_user(client, email, business="Acme Clinic", password="Password123"):
    resp = await client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": "Test User",
            "business_name": business,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def login_user(client, email, password="Password123"):
    resp = await client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def auth_header(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}
