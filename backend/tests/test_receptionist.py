"""AI receptionist configuration tests: create, update, greeting, activation, permissions."""
from app.modules.receptionist.service import build_greeting
from tests.helpers import (
    VALID_PROFILE,
    add_member,
    auth_header,
    configure_business,
    register_user,
)


# ---------- Create ----------
async def test_receptionist_requires_authentication(client):
    assert (await client.get("/receptionist")).status_code == 401
    assert (await client.post("/receptionist", json={"name": "Asha"})).status_code == 401


async def test_get_before_create_is_404(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.get("/receptionist", headers=auth_header(owner))
    assert resp.status_code == 404


async def test_create_with_name_only_uses_business_type_defaults(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.put("/business/profile", headers=headers, json=VALID_PROFILE)  # clinic

    resp = await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Asha"
    assert body["status"] == "inactive"  # never active until the owner activates it
    assert body["personality"] == "professional"  # clinic default
    assert body["language"] == "auto"  # business supports en + hi
    assert "112" in body["escalation_instructions"]  # clinic emergency rule
    assert body["fallback_response"]  # polite "I don't know" fallback
    assert body["faqs"] == []  # no invented FAQs
    assert body["max_call_duration_seconds"] == 600
    assert body["transfer_phone"] is None


async def test_single_language_business_defaults_to_that_language(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.put(
        "/business/languages", headers=headers, json={"languages": ["hi"], "primary_language": "hi"}
    )
    resp = await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    assert resp.json()["language"] == "hi"


async def test_explicit_values_override_defaults_and_faqs_get_ids(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.post(
        "/receptionist",
        headers=auth_header(owner),
        json={
            "name": "Asha",
            "personality": "friendly",
            "welcome_message": "Hi, this is {name} at {business}.",
            "transfer_phone": "+917612345678",
            "max_call_duration_seconds": 300,
            "faqs": [{"question": "Where are you?", "answer": "12 Main Road"}],
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["personality"] == "friendly"
    assert body["transfer_phone"] == "+917612345678"
    assert body["max_call_duration_seconds"] == 300
    assert len(body["faqs"]) == 1 and body["faqs"][0]["id"]


async def test_create_twice_conflicts(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    assert (await client.post("/receptionist", headers=headers, json={"name": "A"})).status_code == 201
    assert (await client.post("/receptionist", headers=headers, json={"name": "B"})).status_code == 409


async def test_create_validation(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    bad_payloads = [
        {"name": ""},
        {"name": "A", "personality": "rude"},
        {"name": "A", "language": "fr"},
        {"name": "A", "transfer_phone": "12345"},
        {"name": "A", "max_call_duration_seconds": 5},
        {"name": "A", "max_call_duration_seconds": 100000},
        {"name": "A", "faqs": [{"question": "hi", "answer": "x"}]},  # question too short
    ]
    for payload in bad_payloads:
        resp = await client.post("/receptionist", headers=headers, json=payload)
        assert resp.status_code == 422, payload


async def test_language_must_be_enabled_for_the_business(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.put(
        "/business/languages", headers=headers, json={"languages": ["en"], "primary_language": "en"}
    )
    # Hindi is not enabled for this business.
    resp = await client.post("/receptionist", headers=headers, json={"name": "Asha", "language": "hi"})
    assert resp.status_code == 422

    created = await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    assert created.status_code == 201
    upd = await client.put("/receptionist", headers=headers, json={"language": "hi"})
    assert upd.status_code == 422
    ok = await client.put("/receptionist", headers=headers, json={"language": "en"})
    assert ok.status_code == 200


# ---------- Update ----------
async def test_partial_update_changes_only_sent_fields(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    created = (
        await client.post(
            "/receptionist", headers=headers, json={"name": "Asha", "personality": "formal"}
        )
    ).json()

    resp = await client.put("/receptionist", headers=headers, json={"speaking_style": "Slow and calm"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["speaking_style"] == "Slow and calm"
    assert body["name"] == "Asha"
    assert body["personality"] == "formal"
    assert body["id"] == created["id"]


async def test_update_before_create_is_404(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.put("/receptionist", headers=auth_header(owner), json={"name": "X"})
    assert resp.status_code == 404


async def test_null_name_is_ignored_but_null_transfer_phone_clears_it(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.post(
        "/receptionist", headers=headers, json={"name": "Asha", "transfer_phone": "+917612345678"}
    )

    resp = await client.put("/receptionist", headers=headers, json={"name": None})
    assert resp.json()["name"] == "Asha"  # null does not erase required fields
    assert resp.json()["transfer_phone"] == "+917612345678"

    cleared = await client.put("/receptionist", headers=headers, json={"transfer_phone": None})
    assert cleared.json()["transfer_phone"] is None


async def test_faq_update_replaces_list_and_keeps_existing_ids(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    created = (
        await client.post(
            "/receptionist",
            headers=headers,
            json={"name": "Asha", "faqs": [{"question": "Timings?", "answer": "9 to 5"}]},
        )
    ).json()
    faq_id = created["faqs"][0]["id"]

    resp = await client.put(
        "/receptionist",
        headers=headers,
        json={
            "faqs": [
                {"id": faq_id, "question": "Timings?", "answer": "9 to 6"},
                {"question": "Parking?", "answer": "Yes, free"},
            ]
        },
    )
    faqs = resp.json()["faqs"]
    assert len(faqs) == 2
    assert faqs[0]["id"] == faq_id and faqs[0]["answer"] == "9 to 6"
    assert faqs[1]["id"] and faqs[1]["id"] != faq_id


async def test_update_validation(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    for payload in (
        {"personality": "rude"},
        {"transfer_phone": "not-a-phone"},
        {"max_call_duration_seconds": 10},
    ):
        resp = await client.put("/receptionist", headers=headers, json=payload)
        assert resp.status_code == 422, payload


# ---------- Presets ----------
async def test_personality_presets(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.get("/receptionist/presets", headers=auth_header(owner))
    assert resp.status_code == 200
    assert {p["key"] for p in resp.json()} == {
        "professional", "friendly", "formal", "helpful", "conversational",
    }


# ---------- Greeting and AI disclosure ----------
def test_greeting_always_discloses_ai_english():
    text = build_greeting(
        welcome_message="", business_name="Acme Clinic", receptionist_name="Asha", language="en"
    )
    assert "Acme Clinic" in text and "Asha" in text
    assert "AI assistant" in text


def test_greeting_always_discloses_ai_hindi_and_auto():
    hi = build_greeting(welcome_message="", business_name="Acme", receptionist_name="Asha", language="hi")
    assert "एआई" in hi
    auto = build_greeting(welcome_message="", business_name="Acme", receptionist_name="Asha", language="auto")
    assert "AI assistant" in auto and "एआई" in auto


def test_custom_welcome_message_cannot_remove_disclosure():
    text = build_greeting(
        welcome_message="Hello from {business}! I am a real person named {name}.",
        business_name="Acme",
        receptionist_name="Asha",
        language="en",
    )
    assert text.startswith("Hello from Acme!")
    assert text.endswith("This call is answered by an AI assistant.")


def test_welcome_message_braces_do_not_break_or_inject():
    text = build_greeting(
        welcome_message="Hi {business} {unknown} {0} {__class__}",
        business_name="Acme",
        receptionist_name="Asha",
        language="en",
    )
    assert "{unknown}" in text and "{0}" in text and "{__class__}" in text
    assert "Hi Acme" in text


async def test_greeting_endpoint(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.post(
        "/receptionist",
        headers=headers,
        json={"name": "Asha", "language": "en", "welcome_message": "Welcome to {business}."},
    )
    resp = await client.get("/receptionist/greeting", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["language"] == "en"
    assert body["greeting"].startswith("Welcome to Acme Clinic.")
    assert "AI assistant" in body["greeting"]


# ---------- Activation gating ----------
async def test_cannot_activate_before_receptionist_exists(client):
    owner = await register_user(client, "owner@acme.com")
    resp = await client.post("/receptionist/activate", headers=auth_header(owner))
    assert resp.status_code == 404


async def test_activation_blocked_until_business_is_configured(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.post("/receptionist", headers=headers, json={"name": "Asha"})

    blocked = await client.post("/receptionist/activate", headers=headers)
    assert blocked.status_code == 422
    detail = blocked.json()["detail"]
    assert set(detail["missing"]) == {"business_category", "operating_hours", "services"}

    # Still inactive after the failed attempt.
    assert (await client.get("/receptionist", headers=headers)).json()["status"] == "inactive"


async def test_activate_and_deactivate_after_business_is_configured(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await configure_business(client, owner)
    await client.post("/receptionist", headers=headers, json={"name": "Asha"})

    active = await client.post("/receptionist/activate", headers=headers)
    assert active.status_code == 200
    assert active.json()["status"] == "active"

    inactive = await client.post("/receptionist/deactivate", headers=headers)
    assert inactive.status_code == 200
    assert inactive.json()["status"] == "inactive"


async def test_partial_setup_reports_only_remaining_gaps(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)
    await client.put("/business/profile", headers=headers, json=VALID_PROFILE)
    await client.post("/receptionist", headers=headers, json={"name": "Asha"})

    blocked = await client.post("/receptionist/activate", headers=headers)
    assert set(blocked.json()["detail"]["missing"]) == {"operating_hours", "services"}


# ---------- Onboarding link ----------
async def test_creating_receptionist_completes_onboarding_step(client):
    owner = await register_user(client, "owner@acme.com")
    headers = auth_header(owner)

    before = (await client.get("/business/onboarding", headers=headers)).json()
    assert {s["key"]: s["status"] for s in before["steps"]}["receptionist"] == "pending"

    await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    after = (await client.get("/business/onboarding", headers=headers)).json()
    assert {s["key"]: s["status"] for s in after["steps"]}["receptionist"] == "complete"


# ---------- Permissions ----------
async def test_staff_cannot_read_or_manage_receptionist(client):
    owner = await register_user(client, "owner@acme.com")
    await client.post("/receptionist", headers=auth_header(owner), json={"name": "Asha"})
    staff = await add_member(client, owner, "staff@acme.com", "staff")
    headers = auth_header(staff)

    assert (await client.get("/receptionist", headers=headers)).status_code == 403
    assert (await client.put("/receptionist", headers=headers, json={"name": "X"})).status_code == 403
    assert (await client.post("/receptionist/activate", headers=headers)).status_code == 403
    assert (await client.get("/receptionist/greeting", headers=headers)).status_code == 403


async def test_receptionist_manager_can_manage_receptionist(client):
    owner = await register_user(client, "owner@acme.com")
    rm = await add_member(client, owner, "rm@acme.com", "receptionist_manager")
    headers = auth_header(rm)

    created = await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    assert created.status_code == 201
    assert (await client.put("/receptionist", headers=headers, json={"name": "Asha 2"})).status_code == 200
    assert (await client.get("/receptionist/greeting", headers=headers)).status_code == 200


# ---------- Tenant isolation ----------
async def test_receptionist_is_isolated_between_organizations(client, db):
    a = await register_user(client, "owner-a@a.com", business="Org A")
    b = await register_user(client, "owner-b@b.com", business="Org B")

    await client.post(
        "/receptionist",
        headers=auth_header(a),
        json={"name": "Alpha", "faqs": [{"question": "Secret?", "answer": "A-only answer"}]},
    )

    # B has no receptionist, and cannot see or touch A's.
    assert (await client.get("/receptionist", headers=auth_header(b))).status_code == 404
    assert (await client.put("/receptionist", headers=auth_header(b), json={"name": "Hacked"})).status_code == 404
    assert (await client.post("/receptionist/activate", headers=auth_header(b))).status_code == 404

    # B can create its own, independent of A's.
    created_b = await client.post("/receptionist", headers=auth_header(b), json={"name": "Beta"})
    assert created_b.status_code == 201
    assert created_b.json()["faqs"] == []

    a_view = (await client.get("/receptionist", headers=auth_header(a))).json()
    assert a_view["name"] == "Alpha"
    assert a_view["faqs"][0]["answer"] == "A-only answer"
    assert await db.receptionists.count_documents({}) == 2


async def test_greeting_uses_own_business_name(client):
    a = await register_user(client, "owner-a@a.com", business="Org A")
    b = await register_user(client, "owner-b@b.com", business="Org B")
    for tokens in (a, b):
        await client.post("/receptionist", headers=auth_header(tokens), json={"name": "Asha", "language": "en"})

    ga = (await client.get("/receptionist/greeting", headers=auth_header(a))).json()["greeting"]
    gb = (await client.get("/receptionist/greeting", headers=auth_header(b))).json()["greeting"]
    assert "Org A" in ga and "Org B" not in ga
    assert "Org B" in gb and "Org A" not in gb
