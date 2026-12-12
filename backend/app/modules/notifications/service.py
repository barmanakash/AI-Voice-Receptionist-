"""Outbox: events are saved to MongoDB, and a background worker delivers them with retries.

Queueing never raises, so a notification problem cannot break a booking or a call.
Delivery is at-least-once. WhatsApp to customers requires their recorded opt-in.
"""
import asyncio
import logging
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.security import ensure_aware, utcnow
from app.core.tenant import TenantCollection
from app.modules.notifications import providers

logger = logging.getLogger("voice_receptionist.notifications")
MAX_ATTEMPTS = 5
DEFAULTS = {"alert_email": None, "booking_messages": True, "reminders": True,
            "lead_alerts": True, "call_summaries": False}


async def get_prefs(db, org_id) -> dict:
    doc = await TenantCollection(db.notification_settings, org_id).find_one() or {}
    return {k: doc.get(k, v) for k, v in DEFAULTS.items()}


async def _queue(db, org_id, key, channel, to, subject, body, send_at=None, appointment=None):
    now = utcnow()
    try:
        await TenantCollection(db.notifications, org_id).insert_one({
            "key": f"{key}:{channel}", "channel": channel, "to": to, "subject": subject,
            "body": body, "status": "pending", "attempts": 0, "send_at": send_at or now,
            "appointment_id": appointment and appointment["_id"],
            "start_at": appointment and appointment["start_at"],
            "created_at": now, "expires_at": now + timedelta(days=90)})
    except DuplicateKeyError:
        pass


async def appointment_event(db, org_id, appointment: dict, event: str) -> None:
    """event: confirmed | rescheduled | cancelled. Confirmed and rescheduled also set a reminder."""
    try:
        prefs = await get_prefs(db, org_id)
        business = await db.businesses.find_one({"organization_id": org_id})
        start = ensure_aware(appointment["start_at"])
        when = start.astimezone(ZoneInfo(business["timezone"])).strftime("%d %b %Y, %I:%M %p")
        customer = appointment["customer"]
        targets = []
        if customer.get("email"):
            targets.append(("email", customer["email"]))
        if customer.get("whatsapp_opt_in") and get_settings().whatsapp_provider != "none":
            targets.append(("whatsapp", customer["phone"]))
        stamp = f"{appointment['_id']}:{int(start.timestamp())}"
        remind_at = start - timedelta(hours=get_settings().reminder_hours)
        for channel, to in targets:
            text = f"{business['name']}: your {appointment['service_name']} appointment on {when}"
            if prefs["booking_messages"]:
                await _queue(db, org_id, f"{event}:{stamp}:{utcnow().timestamp()}", channel, to,
                             f"Appointment {event}", f"{text} is {event}.")
            if prefs["reminders"] and event != "cancelled" and remind_at > utcnow():
                await _queue(db, org_id, f"reminder:{stamp}", channel, to, "Appointment reminder",
                             f"Reminder. {text}.", send_at=remind_at, appointment=appointment)
    except Exception:  # noqa: BLE001
        logger.exception("Could not queue appointment notification")


async def owner_alert(db, org_id, kind: str, key: str, subject: str, body: str) -> None:
    """kind is the preference name: lead_alerts or call_summaries."""
    try:
        prefs = await get_prefs(db, org_id)
        if prefs[kind] and prefs["alert_email"]:
            await _queue(db, org_id, f"{kind}:{key}", "email", prefs["alert_email"], subject, body)
    except Exception:  # noqa: BLE001
        logger.exception("Could not queue owner alert")


async def _obsolete(db, note: dict) -> bool:
    """A reminder is dropped if its appointment was cancelled or moved."""
    if not note.get("appointment_id"):
        return False
    current = await db.appointments.find_one(
        {"_id": note["appointment_id"], "organization_id": note["organization_id"]})
    return (not current or current["status"] != "booked"
            or ensure_aware(current["start_at"]) != ensure_aware(note["start_at"])
            or ensure_aware(note["start_at"]) <= utcnow().astimezone(timezone.utc))


async def deliver_due(db) -> None:
    now = utcnow()
    await db.notifications.update_many(  # recover messages left behind by a crash
        {"status": "sending", "locked_at": {"$lt": now - timedelta(minutes=10)}},
        {"$set": {"status": "pending"}})
    for _ in range(50):
        note = await db.notifications.find_one_and_update(
            {"status": "pending", "send_at": {"$lte": now}},
            {"$set": {"status": "sending", "locked_at": now}, "$inc": {"attempts": 1}})
        if not note:
            return
        attempts = note["attempts"] + 1  # the returned document is from before the update
        try:
            if await _obsolete(db, note):
                changes = {"status": "skipped"}
            elif note["channel"] == "email":
                changes = {"status": await asyncio.to_thread(
                    providers.send_email, note["to"], note["subject"], note["body"])}
            else:
                changes = {"status": await asyncio.to_thread(
                    providers.send_whatsapp, note["to"], note["body"])}
        except Exception as exc:  # noqa: BLE001
            logger.warning("Notification %s failed: %s", note["_id"], type(exc).__name__)
            changes = {"status": "failed" if attempts >= MAX_ATTEMPTS else "pending",
                       "send_at": now + timedelta(minutes=2 ** attempts),
                       "error": type(exc).__name__}
        await db.notifications.update_one({"_id": note["_id"]}, {"$set": changes})


async def worker(db) -> None:
    while True:
        try:
            await deliver_due(db)
        except Exception as exc:  # noqa: BLE001 - e.g. MongoDB not running yet
            logger.warning("Notification worker: %s", type(exc).__name__)
        await asyncio.sleep(get_settings().notification_poll_seconds)
