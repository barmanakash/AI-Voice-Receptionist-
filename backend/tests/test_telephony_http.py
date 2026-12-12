"""Phase 11 tests: phone numbers, the Exotel callback, one-time stream tokens, tenant routing.

These use the real application with an in-memory database. They prove our own logic; they do
NOT prove anything about Exotel itself (that needs a live account, see docs/03_TELEPHONY.md).
"""
from datetime import timedelta

from langchain_core.messages import AIMessage

from app.core.config import Settings, get_settings
from app.core.db import ensure_indexes
from app.core.security import hash_token, utcnow
from app.main import app
from app.modules.agents import service as agent
from app.modules.telephony import service
from tests.helpers import add_member, auth_header, configure_business, register_user

SECRET = "s3cret-" + "x" * 30
NUMBER_A = "+918044556677"
NUMBER_B = "+918044556688"
CALL = "/telephony/exotel/{secret}/resolve"


class ScriptedModel:
    def __init__(self, *replies):
        self.replies = list(replies)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return self.replies.pop(0)


def enable_telephony(**overrides):
    values = {"telephony_provider": "exotel", "webhook_secret": SECRET,
              "exotel_numbers": f"{NUMBER_A},{NUMBER_B}", "backend_url": "https://example.test"}
    values.update(overrides)
    app.dependency_overrides[get_settings] = lambda: Settings(**values)


def speech_available(monkeypatch):
    async def fine():
        return None
    monkeypatch.setattr("app.modules.telephony.router.ensure_speech", fine)


async def business(client, db, email, name, *, active=True):
    """A registered business with a configured receptionist (active unless told otherwise)."""
    tokens = await register_user(client, email, business=name)
    await configure_business(client, tokens)
    created = await client.post("/receptionist", headers=auth_header(tokens), json={"name": "Asha"})
    assert created.status_code in (200, 201), created.text
    org = (await db.organizations.find_one({"name": name}))["_id"]
    if active:
        await db.receptionists.update_one({"organization_id": org}, {"$set": {"status": "active"}})
    return tokens, org


def incoming(call_id="CA1", to=NUMBER_A, **extra):
    params = {"CallSid": call_id, "From": "09876543210", "To": to.replace("+91", "0"),
              "Direction": "incoming", **extra}
    return params


async def resolve(client, params, secret=SECRET):
    return await client.get(CALL.format(secret=secret), params=params)


# ---------- inert by default ----------
async def test_real_call_endpoints_do_nothing_unless_configured(client, db):
    tokens, _ = await business(client, db, "o@a.com", "Org A")
    enable_telephony(telephony_provider="simulator", webhook_secret="")  # ignore any local .env
    assert (await resolve(client, incoming())).status_code == 404  # simulator only: nothing real is exposed
    status = (await client.get("/telephony/status", headers=auth_header(tokens))).json()
    assert status == {"provider": "simulator", "real_calls_enabled": False, "capabilities": None}

    enable_telephony(webhook_secret="too-short")  # a weak secret must not enable real calls
    assert (await resolve(client, incoming(), secret="too-short")).status_code == 404


async def test_status_reports_what_the_provider_can_and_cannot_do(client, db):
    tokens, _ = await business(client, db, "o@a.com", "Org A")
    enable_telephony()
    status = (await client.get("/telephony/status", headers=auth_header(tokens))).json()
    assert status["real_calls_enabled"] is True
    assert status["capabilities"]["media_stream"] is True
    assert status["capabilities"]["transfer"] is False


async def test_production_requires_an_https_public_address(client, db):
    enable_telephony(app_env="production", backend_url="http://insecure.test",
                     jwt_secret="p" * 40)
    assert (await resolve(client, incoming())).status_code == 404


# ---------- a business's phone numbers ----------
async def test_owner_connects_lists_and_removes_a_number(client, db):
    enable_telephony()
    await ensure_indexes(db)
    tokens, org = await business(client, db, "o@a.com", "Org A")
    headers = auth_header(tokens)

    created = await client.post("/phone-numbers", headers=headers, json={"number": "+91 80445 56677"})
    assert created.status_code == 201, created.text
    assert created.json()["number"] == NUMBER_A and created.json()["provider"] == "exotel"
    assert "phone_number" in (await db.businesses.find_one({"organization_id": org}))["completed_steps"]

    listed = (await client.get("/phone-numbers", headers=headers)).json()
    assert [n["number"] for n in listed] == [NUMBER_A]

    assert (await client.delete(f"/phone-numbers/{listed[0]['id']}", headers=headers)).status_code == 204
    assert (await client.get("/phone-numbers", headers=headers)).json() == []
    assert (await client.delete(f"/phone-numbers/{listed[0]['id']}", headers=headers)).status_code == 404


async def test_only_platform_numbers_can_be_connected_and_each_only_once(client, db):
    enable_telephony()
    await ensure_indexes(db)
    tokens_a, _ = await business(client, db, "a@a.com", "Org A")
    tokens_b, _ = await business(client, db, "b@b.com", "Org B")
    a, b = auth_header(tokens_a), auth_header(tokens_b)

    assert (await client.post("/phone-numbers", headers=a, json={"number": "+919999999999"})).status_code == 422
    assert (await client.post("/phone-numbers", headers=a, json={"number": "hello"})).status_code == 422
    assert (await client.post("/phone-numbers", headers=a, json={"number": NUMBER_A})).status_code == 201
    assert (await client.post("/phone-numbers", headers=a, json={"number": NUMBER_A})).status_code == 409
    assert (await client.post("/phone-numbers", headers=b, json={"number": NUMBER_A})).status_code == 409
    assert (await client.post("/phone-numbers", headers=b, json={"number": NUMBER_B})).status_code == 201


async def test_numbers_are_private_to_their_business_and_staff_cannot_change_them(client, db):
    enable_telephony()
    await ensure_indexes(db)
    tokens_a, _ = await business(client, db, "a@a.com", "Org A")
    tokens_b, _ = await business(client, db, "b@b.com", "Org B")
    created = await client.post("/phone-numbers", headers=auth_header(tokens_a), json={"number": NUMBER_A})
    number_id = created.json()["id"]

    assert (await client.get("/phone-numbers", headers=auth_header(tokens_b))).json() == []
    assert (await client.delete(f"/phone-numbers/{number_id}", headers=auth_header(tokens_b))).status_code == 404

    staff = auth_header(await add_member(client, tokens_a, "s@a.com", "staff"))
    assert (await client.get("/phone-numbers", headers=staff)).status_code == 200
    assert (await client.post("/phone-numbers", headers=staff, json={"number": NUMBER_B})).status_code == 403
    assert (await client.delete(f"/phone-numbers/{number_id}", headers=staff)).status_code == 403


# ---------- the Exotel callback ----------
async def connected_business(client, db, monkeypatch, name="Org A", number=NUMBER_A, **kw):
    enable_telephony()
    speech_available(monkeypatch)
    await ensure_indexes(db)
    tokens, org = await business(client, db, f"o@{name.replace(' ', '')}.com", name, **kw)
    assert (await client.post("/phone-numbers", headers=auth_header(tokens), json={"number": number})).status_code == 201
    return tokens, org


async def test_incoming_call_creates_a_record_and_returns_a_one_time_stream_url(client, db, monkeypatch):
    tokens, org = await connected_business(client, db, monkeypatch)
    response = await resolve(client, incoming())
    assert response.status_code == 200, response.text
    url = response.json()["url"]
    assert url.startswith("wss://example.test/telephony/exotel/stream/") and url.endswith("?sample-rate=16000")

    calls = (await client.get("/calls", headers=auth_header(tokens))).json()
    assert len(calls) == 1
    call = calls[0]
    assert (call["channel"], call["status"], call["provider_call_id"]) == ("exotel", "in_progress", "CA1")
    assert (call["customer_number"], call["business_number"]) == ("+919876543210", NUMBER_A)

    # Only a hash of the token is stored, never the token itself.
    token = url.split("/stream/")[1].split("?")[0]
    stored = await db.telephony_sessions.find_one({"call_id": "CA1"})
    assert stored["token_hash"] == hash_token(token) and token not in str(stored)
    assert stored["organization_id"] == org


async def test_wrong_secret_bad_requests_and_unknown_numbers_are_refused(client, db, monkeypatch):
    await connected_business(client, db, monkeypatch)
    assert (await resolve(client, incoming(), secret="wrong-" + "x" * 30)).status_code == 404
    assert (await resolve(client, {**incoming(), "CallSid": ""})).status_code == 422
    assert (await resolve(client, incoming(Direction="outbound-dial"))).status_code == 422
    assert (await resolve(client, incoming(to=NUMBER_B))).status_code == 404  # not connected to anyone
    assert await db.calls.count_documents({}) == 0  # nothing was recorded for refused calls


async def test_a_business_whose_receptionist_is_not_active_cannot_take_calls(client, db, monkeypatch):
    await connected_business(client, db, monkeypatch, active=False)
    assert (await resolve(client, incoming())).status_code == 409
    assert await db.calls.count_documents({}) == 0


async def test_the_same_provider_call_id_cannot_be_accepted_twice(client, db, monkeypatch):
    await connected_business(client, db, monkeypatch)
    assert (await resolve(client, incoming("CA9"))).status_code == 200
    assert (await resolve(client, incoming("CA9"))).status_code == 409
    assert await db.calls.count_documents({"provider_call_id": "CA9"}) == 1


async def test_speech_unavailable_refuses_the_call_before_anything_is_recorded(client, db, monkeypatch):
    await connected_business(client, db, monkeypatch)

    async def broken():
        from fastapi import HTTPException
        raise HTTPException(503, "Speech processing is unavailable")
    monkeypatch.setattr("app.modules.telephony.router.ensure_speech", broken)
    assert (await resolve(client, incoming())).status_code == 503
    assert await db.calls.count_documents({}) == 0


async def test_each_number_routes_to_its_own_business_only(client, db, monkeypatch):
    tokens_a, _ = await connected_business(client, db, monkeypatch, "Org A", NUMBER_A)
    tokens_b, _ = await connected_business(client, db, monkeypatch, "Org B", NUMBER_B)
    assert (await resolve(client, incoming("CA1", NUMBER_A))).status_code == 200
    assert (await resolve(client, incoming("CA2", NUMBER_B))).status_code == 200

    ids_a = [c["provider_call_id"] for c in (await client.get("/calls", headers=auth_header(tokens_a))).json()]
    ids_b = [c["provider_call_id"] for c in (await client.get("/calls", headers=auth_header(tokens_b))).json()]
    assert ids_a == ["CA1"] and ids_b == ["CA2"]


# ---------- the stream token ----------
async def test_stream_token_works_once_and_carries_the_call_details(client, db, monkeypatch):
    _, org = await connected_business(client, db, monkeypatch)
    url = (await resolve(client, incoming())).json()["url"]
    token = url.split("/stream/")[1].split("?")[0]

    claim = await service.claim_stream_token(db, token)
    assert claim["organization_id"] == org and claim["call_id"] == "CA1"
    assert "AI assistant" in claim["greeting"]  # callers are always told they are talking to an AI
    assert await service.claim_stream_token(db, token) is None  # second use is refused


async def test_unknown_and_expired_tokens_are_refused(client, db, monkeypatch):
    await connected_business(client, db, monkeypatch)
    token = (await resolve(client, incoming())).json()["url"].split("/stream/")[1].split("?")[0]
    assert await service.claim_stream_token(db, "not-a-real-token") is None
    await db.telephony_sessions.update_one({}, {"$set": {"expires_at": utcnow() - timedelta(seconds=1)}})
    assert await service.claim_stream_token(db, token) is None


# ---------- records and regressions ----------
async def test_caller_id_is_kept_when_the_conversation_starts(client, db, monkeypatch):
    tokens, org = await connected_business(client, db, monkeypatch)
    await resolve(client, incoming())
    call = await db.calls.find_one({"provider_call_id": "CA1"})
    reply = await agent.send_message(db, org, str(call["session_id"]), "Hello",
                                     ScriptedModel(AIMessage(content="We open at nine.")))
    assert reply["reply"] == "We open at nine."
    call = await db.calls.find_one({"provider_call_id": "CA1"})
    assert call["customer_number"] == "+919876543210"  # not wiped by the first turn
    assert [m["role"] for m in call["transcript"]] == ["assistant", "user", "assistant"]


async def test_browser_test_calls_still_work_alongside_the_unique_call_id_index(client, db):
    await ensure_indexes(db)
    tokens, _ = await business(client, db, "o@a.com", "Org A")
    for _ in range(2):  # two simulator calls carry no provider call id, so they never collide
        assert (await client.post("/agent/test/sessions", headers=auth_header(tokens))).status_code == 201
    calls = (await client.get("/calls", headers=auth_header(tokens))).json()
    assert [c["channel"] for c in calls] == ["simulator", "simulator"]


async def test_telephony_indexes_exist(db):
    await ensure_indexes(db)
    numbers = await db.phone_numbers.index_information()
    assert any(i.get("unique") and i["key"] == [("provider", 1), ("number", 1)] for i in numbers.values())
    sessions = await db.telephony_sessions.index_information()
    assert any(i.get("unique") and i["key"] == [("token_hash", 1)] for i in sessions.values())
    assert any(i.get("expireAfterSeconds") == 0 for i in sessions.values())
