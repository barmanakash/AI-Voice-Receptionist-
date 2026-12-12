"""Billing endpoints and the Razorpay webhook."""
import hashlib
import hmac
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.db import get_database
from app.modules.authentication.dependencies import AuthContext, require_permission
from app.modules.billing import service

router = APIRouter(prefix="/billing", tags=["billing"])
manage = require_permission("billing:manage")


class SubscribeIn(BaseModel):
    plan: Literal["starter", "growth", "business"]


@router.get("")
async def overview(ctx: AuthContext = Depends(manage),
                   db: AsyncIOMotorDatabase = Depends(get_database)):
    sub = await service.get_subscription(db, ctx.organization_id)
    return {
        "plan": sub["plan"], "status": sub["status"], "current_end": sub.get("current_end"),
        "active": service.entitled(sub),
        "used_minutes": await service.used_minutes(db, ctx.organization_id),
        "included_minutes": service.plans()[sub["plan"]]["minutes"],
        "plans": {name: p["minutes"] for name, p in service.plans().items()},
    }


@router.post("/subscribe")
async def subscribe(body: SubscribeIn, ctx: AuthContext = Depends(manage),
                    db: AsyncIOMotorDatabase = Depends(get_database)):
    """Returns Razorpay's hosted payment link. The plan changes only after the webhook."""
    sub = await service.get_subscription(db, ctx.organization_id)
    if sub["plan"] in service.PAID and sub["status"] in ("active", "pending", "halted", "paused"):
        raise HTTPException(409, "Cancel the current subscription before choosing another plan")
    plan_id = service.plans()[body.plan]["razorpay_plan_id"]
    if not plan_id:
        raise HTTPException(503, "This plan is not configured for payment")
    pending = sub.get("pending")
    if pending:
        if pending["plan"] == body.plan:
            return {"payment_url": pending["url"]}
        # Cancel the unpaid link first, so it cannot be paid later by mistake.
        await service.razorpay(f"subscriptions/{pending['id']}/cancel", {"cancel_at_cycle_end": 0})
    created = await service.razorpay("subscriptions", {
        "plan_id": plan_id, "total_count": 12, "customer_notify": 1,
        "notes": {"organization_id": str(ctx.organization_id)}})
    await db.subscriptions.update_one(
        {"_id": sub["_id"]},
        {"$set": {"pending": {"id": created["id"], "plan": body.plan, "url": created["short_url"]}}})
    return {"payment_url": created["short_url"]}


@router.post("/cancel", status_code=202)
async def cancel(ctx: AuthContext = Depends(manage),
                 db: AsyncIOMotorDatabase = Depends(get_database)):
    sub = await service.get_subscription(db, ctx.organization_id)
    if not sub.get("razorpay_id"):
        raise HTTPException(409, "There is no paid subscription")
    await service.razorpay(f"subscriptions/{sub['razorpay_id']}/cancel", {"cancel_at_cycle_end": 1})
    return {"detail": "Cancellation requested. Access continues until the period ends."}


@router.post("/webhook", include_in_schema=False)
async def webhook(request: Request, db: AsyncIOMotorDatabase = Depends(get_database)):
    secret = get_settings().razorpay_webhook_secret
    body = await request.body()
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    given = request.headers.get("x-razorpay-signature", "")
    if not secret or not hmac.compare_digest(expected.encode(), given.encode()):
        raise HTTPException(400, "Invalid signature")
    event_id = request.headers.get("x-razorpay-event-id")
    if not event_id:
        raise HTTPException(400, "Missing event id")
    if not await db.billing_events.find_one({"_id": event_id}):
        await service.apply_event(db, json.loads(body))
        # Recorded after processing, so a crash leads to a retry (processing is repeatable).
        await db.billing_events.update_one(
            {"_id": event_id}, {"$set": {"seen": True}}, upsert=True)
    return {"received": True}
