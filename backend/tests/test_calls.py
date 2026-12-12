"""Phase 10 tests: call history, call records, analytics, retention.

Most tests insert call records straight into the in-memory database so dates and statuses
are exact; one test drives a real (scripted) conversation through the API end to end.
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from bson import ObjectId
from langchain_core.messages import AIMessage

from app.core.config import get_settings
from app.core.db import ensure_indexes
from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.main import app
from app.modules.agents.graph import get_llm
from tests.helpers import add_member, auth_header, configure_business, register_user

IST = ZoneInfo("Asia/Kolkata")


class ScriptedModel:
    def __init__(self, *replies):
        self.replies = list(replies)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return self.replies.pop(0)


def at(day, hour, minute=0):
    """A moment on a business-local (IST) calendar day, as an aware UTC datetime."""
    return datetime.combine(day, time(hour, minute), IST).astimezone(timezone.utc)


async def org_id(db, name):
    return (await db.organizations.find_one({"name": name}))["_id"]


async def add_call(db, org, **overrides):
    now = utcnow()
    doc = {
        "session_id": ObjectId(), "channel": "simulator", "status": "completed", "language": "en",
        "customer_number": None, "started_at": now - timedelta(minutes=10),
        "ended_at": now - timedelta(minutes=5),
        "transcript": [{"role": "assistant", "content": "Hello", "at": now}], "actions": [],
        "intent": "information", "summary": "", "escalated": False, "appointment_id": None,
        "expires_at": now + timedelta(days=90)}
    doc.update(overrides)
    await TenantCollection(db.calls, org).insert_one(doc)
    return doc


async def owner_with_org(client, db, email, business):
    tokens = await register_user(client, email, business=business)
    return auth_header(tokens), tokens, await org_id(db, business)


# ---------- routing and access ----------
async def test_call_and_analytics_routes_are_mounted_and_need_login(client):
    # 401 (not 404) proves the routes are registered and protected.
    assert (await client.get("/calls")).status_code == 401
    assert (await client.get("/analytics/overview")).status_code == 401


async def test_role_permissions_for_calls_and_analytics(client, db):
    headers, owner, org = await owner_with_org(client, db, "o@acme.com", "Acme")
    staff = auth_header(await add_member(client, owner, "s@acme.com", "staff"))
    manager = auth_header(await add_member(client, owner, "m@acme.com", "receptionist_manager"))
    call = await add_call(db, org, status="in_progress")

    assert (await client.get("/calls", headers=staff)).status_code == 200  # staff: calls:read
    assert (await client.get("/analytics/overview", headers=staff)).status_code == 403
    ended = await client.post(f"/calls/session/{call['session_id']}/end", headers=staff)
    assert ended.status_code == 403
    assert (await client.get("/analytics/overview", headers=manager)).status_code == 200


# ---------- tenant isolation ----------
async def test_calls_and_analytics_are_isolated_between_organizations(client, db):
    headers_a, _, org_a = await owner_with_org(client, db, "a@a.com", "Org A")
    headers_b, _, _ = await owner_with_org(client, db, "b@b.com", "Org B")
    call = await add_call(db, org_a, status="in_progress", summary="secret of A")
    call_id = str((await db.calls.find_one({"session_id": call["session_id"]}))["_id"])
    app.dependency_overrides[get_llm] = lambda: ScriptedModel()

    assert len((await client.get("/calls", headers=headers_a)).json()) == 1
    assert (await client.get("/calls", headers=headers_b)).json() == []
    assert (await client.get("/calls?q=secret", headers=headers_b)).json() == []
    assert (await client.get(f"/calls/{call_id}", headers=headers_b)).status_code == 404
    assert (await client.post(f"/calls/{call_id}/summary", headers=headers_b)).status_code == 404
    assert (await client.get("/analytics/overview", headers=headers_b)).json()["total_calls"] == 0

    # B cannot end A's call.
    await client.post(f"/calls/session/{call['session_id']}/end", headers=headers_b)
    assert (await db.calls.find_one({"session_id": call["session_id"]}))["status"] == "in_progress"


# ---------- history: filters, search, pagination ----------
async def test_history_filters_by_status(client, db):
    headers, _, org = await owner_with_org(client, db, "o@acme.com", "Acme")
    now = utcnow()
    await add_call(db, org)  # completed
    await add_call(db, org, status="in_progress", started_at=now - timedelta(minutes=3),
                   ended_at=now - timedelta(minutes=1))  # live
    await add_call(db, org, status="in_progress", started_at=now - timedelta(hours=3),
                   ended_at=now - timedelta(hours=2))  # caller left, never ended

    async def statuses(query):
        resp = await client.get(f"/calls?status={query}", headers=headers)
        assert resp.status_code == 200
        return [c["status"] for c in resp.json()]

    assert await statuses("completed") == ["completed"]
    assert await statuses("in_progress") == ["in_progress"]
    assert await statuses("abandoned") == ["abandoned"]
    assert (await client.get("/calls?status=bogus", headers=headers)).status_code == 422


async def test_history_date_range_uses_business_timezone(client, db):
    headers, _, org = await owner_with_org(client, db, "o@acme.com", "Acme")
    day = (utcnow().astimezone(IST) - timedelta(days=5)).date()
    next_day = day + timedelta(days=1)
    # 23:30 and 00:30 IST are on different local days but the same UTC date.
    await add_call(db, org, started_at=at(day, 23, 30), ended_at=at(day, 23, 35), summary="late")
    await add_call(db, org, started_at=at(next_day, 0, 30), ended_at=at(next_day, 0, 40),
                   summary="early")

    async def summaries(params):
        resp = await client.get(f"/calls?{params}", headers=headers)
        assert resp.status_code == 200, resp.text
        return sorted(c["summary"] for c in resp.json())

    assert await summaries(f"date_to={day}") == ["late"]
    assert await summaries(f"date_from={next_day}") == ["early"]
    assert await summaries(f"date_from={day}&date_to={next_day}") == ["early", "late"]
    bad = await client.get(f"/calls?date_from={next_day}&date_to={day}", headers=headers)
    assert bad.status_code == 422


async def test_history_search_and_field_filters(client, db):
    headers, _, org = await owner_with_org(client, db, "o@acme.com", "Acme")
    await add_call(db, org, customer_number="+919876543210", intent="booking", language="hi",
                   escalated=True, summary="Wants a visit",
                   transcript=[{"role": "user", "content": "I need a root canal", "at": utcnow()}])
    await add_call(db, org)

    async def count(params):
        resp = await client.get(f"/calls?{params}", headers=headers)
        assert resp.status_code == 200, resp.text
        return len(resp.json())

    assert await count("q=root%20canal") == 1  # searches transcript text
    assert await count("q=98765") == 1  # searches phone
    assert await count("q=wants%20a%20visit") == 1  # searches summary
    assert await count("q=(.*") == 0  # search text is never treated as a regex
    assert await count("intent=booking") == 1
    assert await count("language=hi") == 1
    assert await count("escalated=true") == 1
    assert await count("escalated=false") == 1
    assert await count("phone=%2B919876543210") == 1


async def test_history_pagination_total_and_no_transcripts_in_list(client, db):
    headers, _, org = await owner_with_org(client, db, "o@acme.com", "Acme")
    now = utcnow()
    for i in range(5):  # c0 is the newest
        await add_call(db, org, summary=f"c{i}", started_at=now - timedelta(minutes=i + 10),
                       ended_at=now - timedelta(minutes=i + 5))

    page = await client.get("/calls?limit=2&offset=2", headers=headers)
    assert page.status_code == 200
    assert [c["summary"] for c in page.json()] == ["c2", "c3"]
    assert page.headers["X-Total-Count"] == "5"
    assert all("transcript" not in c for c in page.json())

    call_id = page.json()[0]["id"]
    detail = (await client.get(f"/calls/{call_id}", headers=headers)).json()
    assert detail["transcript"][0]["content"] == "Hello"

    assert (await client.get("/calls?limit=0", headers=headers)).status_code == 422
    assert (await client.get("/calls?offset=-1", headers=headers)).status_code == 422


# ---------- a real conversation, end to end ----------
async def test_conversation_is_recorded_and_hangup_completes_it(client, db):
    headers, tokens, org = await owner_with_org(client, db, "o@acme.com", "Acme")
    await configure_business(client, tokens)
    await client.post("/receptionist", headers=headers, json={"name": "Asha"})
    started = await client.post("/agent/test/sessions", headers=headers)
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]

    app.dependency_overrides[get_llm] = lambda: ScriptedModel(AIMessage(content="We open at nine."))
    spoken = await client.post(f"/agent/test/sessions/{session_id}/messages", headers=headers,
                               json={"text": "When do you open?"})
    assert spoken.status_code == 200, spoken.text

    calls = (await client.get("/calls", headers=headers)).json()
    assert [c["status"] for c in calls] == ["in_progress"]

    # Hanging up (what the simulator's button now does) completes the record.
    assert (await client.post(f"/calls/session/{session_id}/end", headers=headers)).status_code == 204
    assert (await client.post(f"/calls/session/{session_id}/end", headers=headers)).status_code == 204
    calls = (await client.get("/calls", headers=headers)).json()
    assert [c["status"] for c in calls] == ["completed"]

    detail = (await client.get(f"/calls/{calls[0]['id']}", headers=headers)).json()
    assert [m["role"] for m in detail["transcript"]] == ["assistant", "user", "assistant"]

    # AI summary is saved on the record.
    app.dependency_overrides[get_llm] = lambda: ScriptedModel(AIMessage(content="Asked opening time."))
    summary = await client.post(f"/calls/{calls[0]['id']}/summary", headers=headers)
    assert summary.json() == {"summary": "Asked opening time."}
    assert (await client.get(f"/calls/{calls[0]['id']}", headers=headers)).json()["summary"] \
        == "Asked opening time."

    # The record is stamped for deletion after the configured retention period.
    stored = await db.calls.find_one({"organization_id": org})
    assert stored["expires_at"] - stored["started_at"] == timedelta(
        days=get_settings().call_retention_days)


# ---------- analytics ----------
async def test_analytics_overview_figures(client, db):
    headers, _, org = await owner_with_org(client, db, "o@acme.com", "Acme")
    now = utcnow()
    await add_call(db, org, started_at=now - timedelta(minutes=70), ended_at=now - timedelta(minutes=60),
                   intent="booking", language="hi", escalated=True)  # 600 s
    await add_call(db, org, started_at=now - timedelta(minutes=30), ended_at=now - timedelta(minutes=29))  # 60 s
    await add_call(db, org, status="in_progress", started_at=now - timedelta(hours=4),
                   ended_at=now - timedelta(hours=3, minutes=58))  # abandoned, 120 s
    await add_call(db, org, started_at=now - timedelta(days=40), ended_at=now - timedelta(days=40))  # outside window

    data = (await client.get("/analytics/overview?days=30", headers=headers)).json()
    assert data["total_calls"] == 3
    assert data["status_counts"] == {"completed": 2, "abandoned": 1}
    assert data["intent_counts"] == {"booking": 1, "information": 2}
    assert data["language_counts"] == {"hi": 1, "en": 2}
    assert data["escalated_calls"] == 1
    assert data["duration_seconds"] == {"average": 260, "median": 120, "shortest": 60, "longest": 600}
    assert data["average_duration_seconds"] == 260
    assert data["usage_minutes"] == 13.0
    assert data["missed_calls"] is None  # not measurable without real telephony
    assert data["data_source"] == "simulator"
    assert data["truncated"] is False
    assert sum(data["calls_by_day"].values()) == 3
    assert 0 in data["calls_by_day"].values()  # days without calls are present as zero
    assert len(data["recent_calls"]) == 3 and all("transcript" not in c for c in data["recent_calls"])

    wider = (await client.get("/analytics/overview?days=60", headers=headers)).json()
    assert wider["total_calls"] == 4
    assert (await client.get("/analytics/overview?days=0", headers=headers)).status_code == 422
    assert (await client.get("/analytics/overview?days=91", headers=headers)).status_code == 422


async def test_analytics_overview_with_no_data(client, db):
    headers, _, _ = await owner_with_org(client, db, "o@acme.com", "Acme")
    data = (await client.get("/analytics/overview", headers=headers)).json()
    assert data["total_calls"] == 0
    assert data["average_duration_seconds"] == 0
    assert data["recent_calls"] == []
    assert data["receptionist_status"] == "not_set_up"


# ---------- retention, data layer, simulator ----------
async def test_call_records_get_a_retention_index(db):
    await ensure_indexes(db)
    info = await db.calls.index_information()
    ttl = [i for i in info.values() if i.get("key") == [("expires_at", 1)]]
    assert ttl and ttl[0]["expireAfterSeconds"] == 0


async def test_tenant_collection_skip_and_projection(db):
    col = TenantCollection(db.things, ObjectId())
    for i in range(5):
        await col.insert_one({"n": i, "big": "x" * 10})
    rows = await col.find_many(sort=[("n", 1)], skip=1, limit=2, projection={"big": 0})
    assert [r["n"] for r in rows] == [1, 2]
    assert all("big" not in r for r in rows)


def test_simulator_hangup_ends_the_call_on_the_server():
    page = (Path(__file__).parents[1] / "app" / "static" / "simulator.html").read_text(encoding="utf-8")
    assert '"/calls/session/"' in page and '"/end"' in page
