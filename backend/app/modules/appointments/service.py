"""Availability and booking.

Double booking is prevented by the database: each appointment holds "seat:time-unit"
keys, and a unique index on (organization_id, locks) rejects a second holder.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.core.validators import to_minutes
from app.modules.notifications import service as notifications

UNIT = 300  # seconds


def find_service(business: dict, wanted: str) -> dict:
    for service in business.get("services", []):
        if wanted.strip().lower() in (service["id"].lower(), service["name"].lower()):
            return service
    raise HTTPException(422, "Unknown service")


def _units(start: datetime, minutes: int) -> range:
    ts = int(start.timestamp())
    return range(ts // UNIT, (ts + minutes * 60 + UNIT - 1) // UNIT)


async def free_slots(db, org_id, business, service, day: date, exclude=None) -> list[dict]:
    """Each slot is {"time": "HH:MM", "start": UTC datetime, "seats": [free seat numbers]}."""
    rules = business["booking_rules"]
    zone = ZoneInfo(business["timezone"])
    today = datetime.now(zone).date()
    if (day.isoformat() in rules["holidays"] or day < today
            or day > today + timedelta(days=rules["max_advance_days"])):
        return []
    hours = next((d for d in business["operating_hours"] if d["day"] == day.weekday()), None)
    if not hours or not hours["is_open"]:
        return []
    midnight = datetime.combine(day, time(), zone)
    nearby = await TenantCollection(db.appointments, org_id).find_many({
        "status": "booked",
        "start_at": {"$gte": midnight - timedelta(days=1), "$lt": midnight + timedelta(days=2)},
    }, limit=5000)
    taken = {lock for a in nearby if a["_id"] != exclude for lock in a["locks"]}

    duration = service["duration_minutes"]
    earliest = utcnow() + timedelta(hours=rules["advance_notice_hours"])
    slots = []
    for interval in hours["intervals"]:
        minute, end = to_minutes(interval["start"]), to_minutes(interval["end"])
        for t in range(minute, end - duration + 1, 15):
            if any(t < to_minutes(b["end"]) and t + duration > to_minutes(b["start"])
                   for b in rules["breaks"]):
                continue
            start = (midnight + timedelta(minutes=t)).astimezone(timezone.utc)
            if start < earliest:
                continue
            units = _units(start, duration + rules["buffer_minutes"])
            seats = [s for s in range(rules["max_bookings_per_slot"])
                     if not any(f"{s}:{u}" in taken for u in units)]
            if seats:
                slots.append({"time": f"{t // 60:02d}:{t % 60:02d}", "start": start, "seats": seats})
    return slots


async def _pick_slot(db, org_id, business, service, day, at, exclude=None) -> dict:
    for slot in await free_slots(db, org_id, business, service, day, exclude):
        if slot["time"] == at:
            return slot
    raise HTTPException(409, "That time is not available")


def _locks(business, service, start, seat) -> list[str]:
    minutes = service["duration_minutes"] + business["booking_rules"]["buffer_minutes"]
    return [f"{seat}:{u}" for u in _units(start, minutes)]


async def book(db, org_id, business, service, day, at, customer: dict, source: str,
               session_id: ObjectId | None = None) -> dict:
    rules = business["booking_rules"]
    if not customer.get("name") or not customer.get("phone"):
        raise HTTPException(422, "Customer name and phone are required")
    if rules["require_customer_email"] and not customer.get("email"):
        raise HTTPException(422, "Customer email is required")
    col = TenantCollection(db.appointments, org_id)
    slot = await _pick_slot(db, org_id, business, service, day, at)
    for seat in slot["seats"]:
        try:
            new_id = await col.insert_one({
                "service_id": service["id"], "service_name": service["name"],
                "start_at": slot["start"], "duration_minutes": service["duration_minutes"],
                "customer": customer, "status": "booked", "source": source,
                "session_id": session_id, "created_at": utcnow(),
                "locks": _locks(business, service, slot["start"], seat)})
        except DuplicateKeyError:
            continue  # someone else took this seat just now
        saved = await col.find_one({"_id": new_id})  # confirm it was persisted
        if not saved:
            break
        await db.customers.update_one(
            {"organization_id": org_id, "phone": customer["phone"]},
            {"$set": {**{k: v for k, v in customer.items() if v}, "last_interaction": utcnow()},
             "$setOnInsert": {"notes": "", "tags": [], "call_count": 0}},
            upsert=True)
        await notifications.appointment_event(db, org_id, saved, "confirmed")
        return saved
    raise HTTPException(409, "That time is not available")


async def get_booked(db, org_id, appointment_id) -> dict:
    try:
        oid = ObjectId(appointment_id)
    except InvalidId:
        oid = None
    doc = oid and await TenantCollection(db.appointments, org_id).find_one(
        {"_id": oid, "status": "booked"})
    if not doc:
        raise HTTPException(404, "Appointment not found")
    return doc


async def reschedule(db, org_id, business, appointment_id, day, at) -> dict:
    doc = await get_booked(db, org_id, appointment_id)
    service = find_service(business, doc["service_id"])
    col = TenantCollection(db.appointments, org_id)
    slot = await _pick_slot(db, org_id, business, service, day, at, exclude=doc["_id"])
    for seat in slot["seats"]:
        try:  # one atomic update: the old time is kept if the new one is taken
            await col.update_one({"_id": doc["_id"], "status": "booked"}, {"$set": {
                "start_at": slot["start"], "duration_minutes": service["duration_minutes"],
                "locks": _locks(business, service, slot["start"], seat)}})
        except DuplicateKeyError:
            continue
        moved = await get_booked(db, org_id, appointment_id)
        await notifications.appointment_event(db, org_id, moved, "rescheduled")
        return moved
    raise HTTPException(409, "That time is not available")


async def cancel(db, org_id, appointment_id) -> None:
    doc = await get_booked(db, org_id, appointment_id)
    await TenantCollection(db.appointments, org_id).update_one(
        {"_id": doc["_id"]}, {"$set": {"status": "cancelled"}, "$unset": {"locks": ""}})
    await notifications.appointment_event(db, org_id, doc, "cancelled")


def view(doc: dict, zone: str) -> dict:
    start = doc["start_at"]
    if not start.tzinfo:
        start = start.replace(tzinfo=timezone.utc)
    keys = ("service_name", "duration_minutes", "customer", "status", "source")
    return {"id": str(doc["_id"]), "start_at": start.astimezone(ZoneInfo(zone)).isoformat(),
            **{k: doc.get(k) for k in keys}}
