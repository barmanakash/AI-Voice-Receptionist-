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


# ---------- Phase 4 helpers ----------
async def add_member(client, owner_tokens, email, role, password="Password123"):
    """Owner adds a team member; returns that member's login tokens."""
    resp = await client.post(
        "/organizations/members",
        headers=auth_header(owner_tokens),
        json={"email": email, "full_name": "Member", "password": password, "role": role},
    )
    assert resp.status_code == 201, resp.text
    return await login_user(client, email, password=password)


VALID_PROFILE = {
    "category": "clinic",
    "name": "Acme Clinic",
    "description": "Family clinic",
    "address": {"line1": "12 Main Road", "city": "Jabalpur", "state": "Madhya Pradesh"},
    "contact": {"phone": "+917612345678", "email": "info@acme.com"},
    "timezone": "Asia/Kolkata",
}

# Monday to Saturday, 09:00-17:00, closed Sunday.
VALID_HOURS = {
    "days": [
        {"day": d, "is_open": True, "intervals": [{"start": "09:00", "end": "17:00"}]}
        for d in range(6)
    ]
}

VALID_SERVICES = {
    "services": [
        {"name": "General consultation", "duration_minutes": 30, "price": 500},
    ]
}


async def configure_business(client, tokens):
    """Fill the minimum business setup (profile, hours, services) via the real API."""
    headers = auth_header(tokens)
    for path, body in (
        ("/business/profile", VALID_PROFILE),
        ("/business/hours", VALID_HOURS),
        ("/business/services", VALID_SERVICES),
    ):
        resp = await client.put(path, headers=headers, json=body)
        assert resp.status_code == 200, resp.text
