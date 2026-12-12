"""Call records: kept separately from temporary agent sessions.

Browser test calls are marked channel="simulator"; real phone calls carry their provider's name
as channel (Phase 11). Only text is stored; audio is never recorded by this application.
"""
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.security import ensure_aware, utcnow
from app.core.tenant import TenantCollection
from app.modules.notifications import service as notifications

# Checked in order: the first action found names the call's intent.
INTENTS = [("book_appointment", "booking"), ("reschedule_appointment", "reschedule"),
           ("cancel_appointment", "cancellation"), ("create_lead", "lead"),
           ("transfer_to_human", "human_help")]

# A call still "in_progress" with no activity for this long is shown as "abandoned"
# (the caller left without the call being ended).
STALE_AFTER = timedelta(minutes=30)


async def start(db, org_id, session_id, greeting: str, language: str, *,
                channel: str = "simulator", provider: str | None = None,
                provider_call_id: str | None = None, customer_number: str | None = None,
                business_number: str | None = None) -> None:
    now = utcnow()
    doc = {
        "session_id": session_id, "channel": channel, "status": "in_progress",
        "language": language, "customer_number": customer_number, "business_number": business_number,
        "started_at": now, "ended_at": now,
        "transcript": [{"role": "assistant", "content": greeting, "at": now}],
        "actions": [], "intent": "information", "summary": "", "escalated": False,
        "appointment_id": None,
        "expires_at": now + timedelta(days=get_settings().call_retention_days)}
    if provider_call_id:
        # Only real calls have these fields, so the unique index on them ignores simulator calls.
        doc["provider"] = provider
        doc["provider_call_id"] = provider_call_id
    await TenantCollection(db.calls, org_id).insert_one(doc)


async def log_turn(db, org_id, session_id, text: str, reply: str, actions: list, state: dict) -> None:
    col = TenantCollection(db.calls, org_id)
    call = await col.find_one({"session_id": session_id})
    if not call:
        return
    now = utcnow()
    done = set(call["actions"]) | set(actions)
    booked = await TenantCollection(db.appointments, org_id).find_one({"session_id": session_id})
    await col.update_one({"session_id": session_id}, {
        "$push": {"transcript": {"$each": [{"role": "user", "content": text, "at": now},
                                           {"role": "assistant", "content": reply, "at": now}]}},
        "$set": {"actions": sorted(done), "ended_at": now, "escalated": state["escalated"],
                 "customer_number": state["details"].get("phone") or call.get("customer_number"),
                 "appointment_id": str(booked["_id"]) if booked else None,
                 "intent": next((label for name, label in INTENTS if name in done), "information")}})
    if state["ended"]:
        await finish(db, org_id, session_id)


async def finish(db, org_id, session_id) -> None:
    """Safe to call twice: only the first call completes the record and counts it."""
    col = TenantCollection(db.calls, org_id)
    changed = await col.update_one(
        {"session_id": session_id, "status": "in_progress"},
        {"$set": {"status": "completed", "ended_at": utcnow()}})
    await TenantCollection(db.agent_sessions, org_id).update_one(
        {"_id": session_id}, {"$set": {"ended": True}})
    if changed:
        call = await col.find_one({"session_id": session_id})
        await notifications.owner_alert(
            db, org_id, "call_summaries", str(session_id), "Call ended",
            f"Caller: {call['customer_number'] or 'unknown'}. Intent: {call['intent']}. "
            f"Needs staff: {'yes' if call['escalated'] else 'no'}.")
        if call["customer_number"]:
            await TenantCollection(db.customers, org_id).update_one(
                {"phone": call["customer_number"]},
                {"$inc": {"call_count": 1}, "$set": {"last_interaction": utcnow()}})


def build_filter(*, intent: str | None = None, phone: str | None = None,
                 escalated: bool | None = None, language: str | None = None,
                 status: str | None = None, q: str = "", date_from: date | None = None,
                 date_to: date | None = None, zone: ZoneInfo | None = None) -> dict:
    """Turns history filters into a MongoDB filter (the organization scope is added later
    by TenantCollection, never here).

    status is one of in_progress / completed / abandoned. "abandoned" is not stored: it is an
    in-progress call that has been silent for STALE_AFTER, so it is matched by time.
    date_from / date_to are inclusive calendar dates in the business's timezone.
    """
    filt: dict = {}
    for key, value in (("intent", intent), ("customer_number", phone),
                       ("escalated", escalated), ("language", language)):
        if value is not None:
            filt[key] = value

    if status == "completed":
        filt["status"] = "completed"
    elif status in ("in_progress", "abandoned"):
        cutoff = utcnow() - STALE_AFTER
        filt["status"] = "in_progress"
        filt["ended_at"] = {"$gte": cutoff} if status == "in_progress" else {"$lt": cutoff}

    zone = zone or ZoneInfo("UTC")
    window: dict = {}
    if date_from:
        window["$gte"] = datetime.combine(date_from, time.min, zone).astimezone(timezone.utc)
    if date_to:
        window["$lt"] = datetime.combine(
            date_to + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    if window:
        filt["started_at"] = window

    if q:
        # Plain-text search; the user's text is escaped so it can never act as a regex.
        pattern = {"$regex": re.escape(q[:100]), "$options": "i"}
        filt["$or"] = [{"customer_number": pattern}, {"summary": pattern},
                       {"transcript.content": pattern}]
    return filt


def view(doc: dict, full: bool = False) -> dict:
    started, ended = ensure_aware(doc["started_at"]), ensure_aware(doc["ended_at"])
    status = doc["status"]
    if status == "in_progress" and utcnow() - ended > STALE_AFTER:
        status = "abandoned"
    keys = ["channel", "language", "customer_number", "business_number", "provider_call_id",
            "intent", "actions", "summary", "escalated", "appointment_id"] + (
        ["transcript"] if full else [])
    return {"id": str(doc["_id"]), "status": status, "started_at": started, "ended_at": ended,
            "duration_seconds": int((ended - started).total_seconds()),
            **{k: doc.get(k) for k in keys}}
