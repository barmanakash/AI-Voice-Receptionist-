"""Booking tools for the agent.

A change is only made after the caller has had a turn to confirm it (enforced here,
not left to the model). Callers can change only bookings made in this conversation,
because a spoken phone number does not prove identity.
"""
from datetime import date

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.tenant import TenantCollection
from app.core.validators import TIME_PATTERN
from app.modules.appointments import service as booking


class Empty(BaseModel):
    pass


class AvailabilityArgs(BaseModel):
    service: str = Field(max_length=100)
    date: date


class When(BaseModel):
    date: date
    time: str = Field(pattern=TIME_PATTERN)


class BookArgs(When):
    service: str = Field(max_length=100)


def _confirmed(ctx, action: str) -> bool:
    pending = ctx.state.get("pending")
    if pending and pending["action"] == action:
        return pending["turn"] < ctx.turn
    ctx.state["pending"] = {"action": action, "turn": ctx.turn}
    return False


ASK = {"done": False, "needs_confirmation": True,
       "note": "Read the details to the caller and ask them to confirm. After they say yes, "
               "call this tool again with the same arguments."}


async def _mine(ctx) -> dict | None:
    return await TenantCollection(ctx.db.appointments, ctx.org_id).find_one(
        {"session_id": ctx.session_id, "status": "booked"})


async def check_availability(ctx, args: AvailabilityArgs):
    service = booking.find_service(ctx.business, args.service)
    slots = await booking.free_slots(ctx.db, ctx.org_id, ctx.business, service, args.date)
    return {"date": args.date.isoformat(), "times": [s["time"] for s in slots][:40]}


async def book_appointment(ctx, args: BookArgs):
    service = booking.find_service(ctx.business, args.service)
    if await _mine(ctx):
        return {"done": False, "note": "This conversation already has a booking. Reschedule it instead."}
    details = ctx.state["details"]
    missing = [k for k in ("name", "phone") if not details.get(k)]
    if missing:
        return {"done": False, "missing": missing}
    if not _confirmed(ctx, f"book:{service['id']}:{args.date}:{args.time}"):
        return ASK
    doc = await booking.book(ctx.db, ctx.org_id, ctx.business, service, args.date, args.time,
                             dict(details), "test_chat", ctx.session_id)
    ctx.state["pending"] = None
    return {"done": True, "appointment": booking.view(doc, ctx.business["timezone"])}


async def reschedule_appointment(ctx, args: When):
    doc = await _mine(ctx)
    if not doc:
        return {"done": False, "note": "No booking from this conversation. Flag for staff."}
    if not _confirmed(ctx, f"move:{args.date}:{args.time}"):
        return ASK
    doc = await booking.reschedule(
        ctx.db, ctx.org_id, ctx.business, str(doc["_id"]), args.date, args.time)
    ctx.state["pending"] = None
    return {"done": True, "appointment": booking.view(doc, ctx.business["timezone"])}


async def cancel_appointment(ctx, args: Empty):
    doc = await _mine(ctx)
    if not doc:
        return {"done": False, "note": "No booking from this conversation. Flag for staff."}
    if not _confirmed(ctx, f"cancel:{doc['_id']}"):
        return ASK
    await booking.cancel(ctx.db, ctx.org_id, str(doc["_id"]))
    ctx.state["pending"] = None
    return {"done": True, "cancelled": True}


def _safe(handler):
    async def run(ctx, args):
        try:
            return await handler(ctx, args)
        except HTTPException as exc:
            return {"done": False, "error": exc.detail}

    return run


BOOKING_TOOLS = {
    "check_appointment_availability": (_safe(check_availability), AvailabilityArgs, "Free times for a service on a date."),
    "book_appointment": (_safe(book_appointment), BookArgs, "Book a slot. Needs saved name and phone."),
    "reschedule_appointment": (_safe(reschedule_appointment), When, "Move this conversation's booking."),
    "cancel_appointment": (_safe(cancel_appointment), Empty, "Cancel this conversation's booking."),
}
