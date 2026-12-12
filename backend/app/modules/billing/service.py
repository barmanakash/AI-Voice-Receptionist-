"""Plans, usage and subscription state. Only verified Razorpay webhooks grant a paid plan."""
import asyncio
import base64
import json
import urllib.request
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core.config import get_settings
from app.core.security import ensure_aware, utcnow
from app.core.tenant import TenantCollection

PAID = ("starter", "growth", "business")


def plans() -> dict:
    s = get_settings()
    return {
        "trial": {"minutes": s.trial_minutes},
        "starter": {"minutes": s.starter_minutes, "razorpay_plan_id": s.razorpay_plan_starter},
        "growth": {"minutes": s.growth_minutes, "razorpay_plan_id": s.razorpay_plan_growth},
        "business": {"minutes": s.business_minutes, "razorpay_plan_id": s.razorpay_plan_business},
    }


async def get_subscription(db, org_id) -> dict:
    """Every organization starts on a time-limited trial, created on first use."""
    now = utcnow()
    await db.subscriptions.update_one(
        {"organization_id": org_id},
        {"$setOnInsert": {"plan": "trial", "status": "active", "created_at": now,
                          "current_end": now + timedelta(days=get_settings().trial_days)}},
        upsert=True)
    return await TenantCollection(db.subscriptions, org_id).find_one()


async def used_minutes(db, org_id) -> float:
    """Real phone minutes this calendar month (UTC). Simulator calls are not metered."""
    month = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    calls = await TenantCollection(db.calls, org_id).find_many(
        {"channel": {"$ne": "simulator"}, "started_at": {"$gte": month}}, limit=100_000)
    seconds = sum((ensure_aware(c["ended_at"]) - ensure_aware(c["started_at"])).total_seconds()
                  for c in calls)
    return round(seconds / 60, 1)


def entitled(sub: dict) -> bool:
    end = sub.get("current_end")
    in_period = bool(end) and ensure_aware(end) > utcnow()
    if sub["plan"] == "trial":
        return in_period
    return sub["status"] in ("active", "pending") or (sub["status"] == "cancelled" and in_period)


async def require_minutes(db, org_id) -> None:
    sub = await get_subscription(db, org_id)
    if not entitled(sub) or await used_minutes(db, org_id) >= plans()[sub["plan"]]["minutes"]:
        raise HTTPException(402, "No call minutes available on this subscription")


async def razorpay(path: str, payload: dict) -> dict:
    s = get_settings()
    if not (s.razorpay_key_id and s.razorpay_key_secret):
        raise HTTPException(503, "Payments are not configured")
    auth = base64.b64encode(f"{s.razorpay_key_id}:{s.razorpay_key_secret}".encode()).decode()
    request = urllib.request.Request(
        f"https://api.razorpay.com/v1/{path}", data=json.dumps(payload).encode(),
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})

    def call():
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)

    try:
        return await asyncio.to_thread(call)
    except Exception:  # noqa: BLE001 - never expose provider errors or keys
        raise HTTPException(502, "The payment provider request failed")


async def apply_event(db, event: dict) -> None:
    """Applies a verified subscription.* webhook. Unknown or outdated events are ignored."""
    entity = (event.get("payload", {}).get("subscription") or {}).get("entity")
    if not event.get("event", "").startswith("subscription.") or not entity:
        return
    sid, created = entity["id"], event.get("created_at", 0)
    sub = await db.subscriptions.find_one(
        {"$or": [{"razorpay_id": sid}, {"pending.id": sid}]})
    if not sub:
        return
    end = entity.get("current_end")
    changes = {"status": entity["status"], "last_event_at": created,
               "current_end": datetime.fromtimestamp(end, timezone.utc) if end else None}
    pending = sub.get("pending") or {}
    if pending.get("id") == sid:
        if entity["status"] != "active":
            return  # not paid yet: keep the current plan
        changes.update(plan=pending["plan"], razorpay_id=sid, pending=None)
    elif created < sub.get("last_event_at", 0):
        return
    await db.subscriptions.update_one({"_id": sub["_id"]}, {"$set": changes})
