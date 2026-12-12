"""Business profile, hours, services, languages, booking rules and onboarding tests."""
from tests.helpers import (
    VALID_HOURS,
    VALID_PROFILE,
    VALID_SERVICES,
    add_member,
    auth_header,
    configure_business,
    register_user,
)


# ---------- Access control ----------
async def test_business_endpoints_require_authentication(client):
    assert (await client.get("/business")).status_code == 401
    assert (await client.put("/business/profile", json=VALID_PROFILE)).status_code == 401
    assert (await client.get("/business/onboarding")).status_code == 401
    assert (await client.get("/business/types")).status_code == 401


async def test_business_types_list(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.get("/business/types", headers=auth_header(owner))
    assert resp.status_code == 200
    keys = {t["key"] for t in resp.json()}
    assert keys == {
        "coaching", "clinic", "real_estate", "hospitality",
        "salon", "home_services", "general",
    }


# ---------- Default business ----------
async def test_business_is_created_with_safe_defaults(client):
    owner = await register_user(client, "owner@acme.com", business="Acme Clinic")
    resp = await client.get("/business", headers=auth_header(owner))
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Acme Clinic"
    assert body["category"] is None
    assert body["services"] == []
    assert body["languages"] == ["en", "hi"]
    # Hours are never invented: all 7 days start closed.
    assert len(body["operating_hours"]) == 7
    assert all(d["is_open"] is False for d in body["operating_hours"])


async def test_get_business_is_idempotent(client, db):
    owner = await register_user(client, "owner@acme.com")
    first = (await client.get("/business", headers=auth_header(owner))).json()
    second = (await client.get("/business", headers=auth_header(owner))).json()
    assert first["id"] == second["id"]
    assert await db.businesses.count_documents({}) == 1


# ---------- Profile ----------
async def test_update_profile(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.put("/business/profile", headers=auth_header(owner), json=VALID_PROFILE)
    assert resp.status_code == 200
    body = resp.json()
    assert body["category"] == "clinic"
    assert body["address"]["city"] == "Jabalpur"
    assert body["contact"]["phone"] == "+917612345678"

    # And it persists.
    again = (await client.get("/business", headers=auth_header(owner))).json()
    assert again["address"]["line1"] == "12 Main Road"


async def test_profile_validation(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)

    for bad in (
        {**VALID_PROFILE, "category": "spaceship"},
        {**VALID_PROFILE, "timezone": "Mars/Olympus"},
        {**VALID_PROFILE, "name": ""},
        {**VALID_PROFILE, "contact": {"phone": "9876543210"}},  # not E.164
        {**VALID_PROFILE, "contact": {"email": "not-an-email"}},
        {**VALID_PROFILE, "contact": {"website": "javascript:alert(1)"}},
    ):
        resp = await client.put("/business/profile", headers=headers, json=bad)
        assert resp.status_code == 422, bad


# ---------- Operating hours ----------
async def test_update_hours_stores_full_week(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.put(
        "/business/hours",
        headers=auth_header(owner),
        json={
            "days": [
                {"day": 0, "is_open": True, "intervals": [{"start": "09:00", "end": "13:00"}, {"start": "14:00", "end": "18:00"}]}
            ]
        },
    )
    assert resp.status_code == 200
    hours = resp.json()["operating_hours"]
    assert len(hours) == 7
    assert hours[0]["is_open"] is True and len(hours[0]["intervals"]) == 2
    # Days that were not sent are closed.
    assert all(h["is_open"] is False for h in hours[1:])


async def test_hours_validation(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)

    def day(**kw):
        return {"days": [{"day": 0, **kw}]}

    cases = {
        "end before start": day(is_open=True, intervals=[{"start": "17:00", "end": "09:00"}]),
        "overlap": day(
            is_open=True,
            intervals=[{"start": "09:00", "end": "13:00"}, {"start": "12:00", "end": "15:00"}],
        ),
        "open without intervals": day(is_open=True, intervals=[]),
        "bad time format": day(is_open=True, intervals=[{"start": "9am", "end": "5pm"}]),
        "day out of range": {"days": [{"day": 7, "is_open": False}]},
        "duplicate day": {
            "days": [{"day": 1, "is_open": False}, {"day": 1, "is_open": False}]
        },
    }
    for label, payload in cases.items():
        resp = await client.put("/business/hours", headers=headers, json=payload)
        assert resp.status_code == 422, label


async def test_closed_day_discards_intervals(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.put(
        "/business/hours",
        headers=auth_header(owner),
        json={"days": [{"day": 2, "is_open": False, "intervals": [{"start": "09:00", "end": "10:00"}]}]},
    )
    assert resp.status_code == 200
    assert resp.json()["operating_hours"][2]["intervals"] == []


# ---------- Services ----------
async def test_services_get_ids_and_replace_list(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)

    resp = await client.put(
        "/business/services",
        headers=headers,
        json={
            "services": [
                {"name": "Consultation", "duration_minutes": 30, "price": 500},
                {"name": "Follow-up", "duration_minutes": 15},
            ]
        },
    )
    assert resp.status_code == 200
    services = resp.json()["services"]
    assert len(services) == 2
    assert all(s["id"] for s in services)
    assert services[0]["currency"] == "INR"
    assert services[1]["price"] is None  # price is optional and never invented

    # Sending a new list replaces the old one; an existing id is preserved.
    keep_id = services[0]["id"]
    resp2 = await client.put(
        "/business/services",
        headers=headers,
        json={"services": [{"id": keep_id, "name": "Consultation (renamed)", "duration_minutes": 45}]},
    )
    assert [s["id"] for s in resp2.json()["services"]] == [keep_id]
    assert resp2.json()["services"][0]["name"] == "Consultation (renamed)"


async def test_services_validation(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    bad_payloads = [
        {"services": [{"name": "X", "price": -1}]},
        {"services": [{"name": "X", "duration_minutes": 1}]},
        {"services": [{"name": "X", "duration_minutes": 9999}]},
        {"services": [{"name": ""}]},
        {"services": [{"name": "X", "currency": "rupees"}]},
        {"services": [{"id": "dup", "name": "A"}, {"id": "dup", "name": "B"}]},
        {"services": [{"id": "has space", "name": "A"}]},
    ]
    for payload in bad_payloads:
        resp = await client.put("/business/services", headers=headers, json=payload)
        assert resp.status_code == 422, payload


# ---------- Languages ----------
async def test_update_languages(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.put(
        "/business/languages",
        headers=auth_header(owner),
        json={"languages": ["hi"], "primary_language": "hi"},
    )
    assert resp.status_code == 200
    assert resp.json()["languages"] == ["hi"]
    assert resp.json()["primary_language"] == "hi"


async def test_languages_validation(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    for payload in (
        {"languages": ["en"], "primary_language": "hi"},  # primary not enabled
        {"languages": ["en", "en"], "primary_language": "en"},  # duplicate
        {"languages": ["fr"], "primary_language": "fr"},  # unsupported
        {"languages": [], "primary_language": "en"},  # empty
    ):
        resp = await client.put("/business/languages", headers=headers, json=payload)
        assert resp.status_code == 422, payload


# ---------- Booking rules ----------
async def test_update_booking_rules(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.put(
        "/business/booking-rules",
        headers=auth_header(owner),
        json={
            "advance_notice_hours": 4,
            "max_advance_days": 60,
            "buffer_minutes": 10,
            "breaks": [{"start": "13:00", "end": "14:00"}],
            "holidays": ["2027-01-26", "2027-01-01"],
            "require_customer_email": True,
        },
    )
    assert resp.status_code == 200
    rules = resp.json()["booking_rules"]
    assert rules["advance_notice_hours"] == 4
    assert rules["breaks"] == [{"start": "13:00", "end": "14:00"}]
    assert rules["holidays"] == ["2027-01-01", "2027-01-26"]  # sorted
    assert rules["require_customer_email"] is True


async def test_booking_rules_validation(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    bad_payloads = [
        {"breaks": [{"start": "13:00", "end": "14:00"}, {"start": "13:30", "end": "15:00"}]},
        {"holidays": ["2027-01-26", "2027-01-26"]},
        {"holidays": ["not-a-date"]},
        {"advance_notice_hours": -1},
        {"max_advance_days": 0},
        {"max_bookings_per_slot": 0},
    ]
    for payload in bad_payloads:
        resp = await client.put("/business/booking-rules", headers=headers, json=payload)
        assert resp.status_code == 422, payload


# ---------- Onboarding progress ----------
async def test_onboarding_starts_empty(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.get("/business/onboarding", headers=auth_header(owner))
    assert resp.status_code == 200
    body = resp.json()
    assert body["completed"] == 0
    assert body["total"] == 9
    assert body["percent"] == 0
    assert body["next_step"] == "business_profile"
    assert body["is_complete"] is False
    assert all(s["status"] == "pending" for s in body["steps"])


async def test_onboarding_progress_and_resume(client):
    """Each saved section advances progress, and progress survives a new session."""
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)

    await client.put("/business/profile", headers=headers, json=VALID_PROFILE)
    await client.put("/business/hours", headers=headers, json=VALID_HOURS)

    body = (await client.get("/business/onboarding", headers=headers)).json()
    status_by_key = {s["key"]: s["status"] for s in body["steps"]}
    assert status_by_key["business_profile"] == "complete"
    assert status_by_key["operating_hours"] == "complete"
    assert status_by_key["services"] == "pending"
    assert body["completed"] == 2
    assert body["next_step"] == "services"  # the owner resumes exactly here

    await client.put("/business/services", headers=headers, json=VALID_SERVICES)
    body = (await client.get("/business/onboarding", headers=headers)).json()
    assert body["next_step"] == "languages"


async def test_incomplete_profile_does_not_complete_step(client):
    """A name and category alone is not enough: address and phone are required."""
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.put(
        "/business/profile", headers=headers, json={"category": "clinic", "name": "Acme"}
    )
    body = (await client.get("/business/onboarding", headers=headers)).json()
    assert {s["key"]: s["status"] for s in body["steps"]}["business_profile"] == "pending"


async def test_skip_only_allowed_for_later_phase_steps(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)

    for step in ("knowledge_base", "phone_number", "test_call"):
        resp = await client.post(f"/business/onboarding/steps/{step}/skip", headers=headers)
        assert resp.status_code == 200, step
        assert {s["key"]: s["status"] for s in resp.json()["steps"]}[step] == "skipped"

    # Core steps cannot be skipped.
    for step in ("business_profile", "services", "receptionist", "not_a_step"):
        resp = await client.post(f"/business/onboarding/steps/{step}/skip", headers=headers)
        assert resp.status_code == 422, step


async def test_full_onboarding_flow_reaches_complete(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)

    await configure_business(client, owner)
    await client.put(
        "/business/languages", headers=headers, json={"languages": ["en", "hi"], "primary_language": "en"}
    )
    await client.put("/business/booking-rules", headers=headers, json={"advance_notice_hours": 2})
    created = await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    assert created.status_code == 201

    mid = (await client.get("/business/onboarding", headers=headers)).json()
    assert mid["is_complete"] is False
    assert mid["next_step"] == "knowledge_base"

    for step in ("knowledge_base", "phone_number", "test_call"):
        last = await client.post(f"/business/onboarding/steps/{step}/skip", headers=headers)

    final = last.json()
    assert final["is_complete"] is True
    assert final["next_step"] is None
    assert final["completed"] == 6  # skipped steps are not counted as completed


# ---------- Permissions ----------
async def test_staff_can_read_but_not_edit_business(client):
    owner = await register_user(client, "owner@acme.com")
    staff = await add_member(client, owner, "staff@acme.com", "staff")
    headers = auth_header(staff)

    assert (await client.get("/business", headers=headers)).status_code == 200
    assert (await client.put("/business/profile", headers=headers, json=VALID_PROFILE)).status_code == 403
    assert (await client.put("/business/hours", headers=headers, json=VALID_HOURS)).status_code == 403
    assert (await client.put("/business/services", headers=headers, json=VALID_SERVICES)).status_code == 403
    assert (
        await client.post("/business/onboarding/steps/test_call/skip", headers=headers)
    ).status_code == 403


async def test_receptionist_manager_cannot_edit_business(client):
    owner = await register_user(client, "owner@acme.com")
    rm = await add_member(client, owner, "rm@acme.com", "receptionist_manager")
    headers = auth_header(rm)
    assert (await client.get("/business", headers=headers)).status_code == 200
    assert (await client.put("/business/profile", headers=headers, json=VALID_PROFILE)).status_code == 403


async def test_business_admin_can_edit_business(client):
    owner = await register_user(client, "owner@acme.com")
    admin = await add_member(client, owner, "admin@acme.com", "business_admin")
    resp = await client.put("/business/profile", headers=auth_header(admin), json=VALID_PROFILE)
    assert resp.status_code == 200


# ---------- Tenant isolation ----------
async def test_business_data_is_isolated_between_organizations(client, db):
    a = await register_user(client, "owner-a@a.com", business="Org A")
    b = await register_user(client, "owner-b@b.com", business="Org B")

    await configure_business(client, a)

    # B sees only its own untouched business, never A's data.
    b_business = (await client.get("/business", headers=auth_header(b))).json()
    assert b_business["name"] == "Org B"
    assert b_business["category"] is None
    assert b_business["services"] == []
    assert b_business["address"]["city"] == ""

    # A's data is intact, and each organization has exactly one business document.
    a_business = (await client.get("/business", headers=auth_header(a))).json()
    assert a_business["address"]["city"] == "Jabalpur"
    assert len(a_business["services"]) == 1
    assert await db.businesses.count_documents({}) == 2

    # B's onboarding is unaffected by A's progress.
    b_progress = (await client.get("/business/onboarding", headers=auth_header(b))).json()
    assert b_progress["completed"] == 0


async def test_client_supplied_organization_id_is_ignored(client, db):
    """Extra organization_id fields in the body must not redirect the write."""
    a = await register_user(client, "owner-a@a.com", business="Org A")
    b = await register_user(client, "owner-b@b.com", business="Org B")
    org_b = await db.organizations.find_one({"name": "Org B"})

    payload = {**VALID_PROFILE, "name": "Hijack attempt", "organization_id": str(org_b["_id"])}
    resp = await client.put("/business/profile", headers=auth_header(a), json=payload)
    assert resp.status_code == 200

    b_business = (await client.get("/business", headers=auth_header(b))).json()
    assert b_business["name"] == "Org B"
    a_business = (await client.get("/business", headers=auth_header(a))).json()
    assert a_business["name"] == "Hijack attempt"  # A may rename only its own business
