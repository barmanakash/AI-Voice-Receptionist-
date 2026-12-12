"""Dashboard figures, computed from the organization's real call, appointment and lead records.

Nothing here is estimated or made up: if a figure cannot be measured yet it is null.
"""
from collections import Counter
from datetime import timedelta
from statistics import median
from zoneinfo import ZoneInfo

from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.modules.businesses.service import get_or_create_business
from app.modules.calls import service as calls

# One dashboard request never loads more than this many calls. If a window holds more,
# the answer says so ("truncated") instead of silently reporting partial numbers as complete.
MAX_CALLS = 10_000


def duration_stats(durations: list[int]) -> dict:
    if not durations:
        return {"average": 0, "median": 0, "shortest": 0, "longest": 0}
    return {"average": sum(durations) // len(durations), "median": int(median(durations)),
            "shortest": min(durations), "longest": max(durations)}


async def overview(db, org_id, days: int) -> dict:
    now = utcnow()
    since = now - timedelta(days=days)
    zone = ZoneInfo((await get_or_create_business(db, org_id))["timezone"])

    col = TenantCollection(db.calls, org_id)
    window = {"started_at": {"$gte": since}}
    total = await col.count(window)
    docs = await col.find_many(window, limit=MAX_CALLS, sort=[("started_at", -1)],
                               projection={"transcript": 0})  # figures never need transcripts
    records = [calls.view(d) for d in docs]
    durations = [c["duration_seconds"] for c in records]
    stats = duration_stats(durations)

    # One entry per local calendar day, including days with no calls, so charts have no gaps.
    per_day = Counter(c["started_at"].astimezone(zone).date() for c in records)
    calls_by_day, day = {}, since.astimezone(zone).date()
    while day <= now.astimezone(zone).date():
        calls_by_day[day.isoformat()] = per_day.get(day, 0)
        day += timedelta(days=1)

    channels = Counter(c["channel"] for c in records)
    receptionist = await TenantCollection(db.receptionists, org_id).find_one()
    return {
        "days": days,
        "data_source": "simulator" if set(channels) <= {"simulator"} else "mixed",
        "truncated": total > len(records),
        "total_calls": len(records),
        "answered_calls": len(records),
        "missed_calls": None,  # cannot be measured until telephony is connected
        "average_duration_seconds": stats["average"],
        "duration_seconds": stats,
        "usage_minutes": round(sum(durations) / 60, 1),
        "status_counts": dict(Counter(c["status"] for c in records)),
        "intent_counts": dict(Counter(c["intent"] for c in records)),
        "language_counts": dict(Counter(c["language"] for c in records)),
        "channel_counts": dict(channels),
        "escalated_calls": sum(1 for c in records if c["escalated"]),
        "appointments_booked": await TenantCollection(db.appointments, org_id).count(
            {"created_at": {"$gte": since}, "status": "booked"}),
        "leads_generated": await TenantCollection(db.leads, org_id).count(
            {"created_at": {"$gte": since}}),
        "calls_by_day": calls_by_day,
        "recent_calls": records[:5],
        "receptionist_status": receptionist["status"] if receptionist else "not_set_up",
    }
