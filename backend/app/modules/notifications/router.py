"""Notification preferences and delivery history."""
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, EmailStr

from app.core.db import get_database
from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.modules.authentication.dependencies import AuthContext, require_permission
from app.modules.notifications import service

router = APIRouter(prefix="/notifications", tags=["notifications"])
manage = require_permission("org:update")


class Prefs(BaseModel):
    alert_email: EmailStr | None = None
    booking_messages: bool = True
    reminders: bool = True
    lead_alerts: bool = True
    call_summaries: bool = False


@router.get("/settings")
async def read_settings(ctx: AuthContext = Depends(manage),
                        db: AsyncIOMotorDatabase = Depends(get_database)):
    return await service.get_prefs(db, ctx.organization_id)


@router.put("/settings")
async def save_settings(body: Prefs, ctx: AuthContext = Depends(manage),
                        db: AsyncIOMotorDatabase = Depends(get_database)):
    col = TenantCollection(db.notification_settings, ctx.organization_id)
    changes = {**body.model_dump(), "updated_at": utcnow()}
    if await col.find_one():
        await col.update_one({}, {"$set": changes})
    else:
        await col.insert_one(changes)
    return await service.get_prefs(db, ctx.organization_id)


@router.get("")
async def history(ctx: AuthContext = Depends(manage),
                  db: AsyncIOMotorDatabase = Depends(get_database)):
    docs = await TenantCollection(db.notifications, ctx.organization_id).find_many(
        sort=[("created_at", -1)], limit=100)
    keys = ("channel", "to", "subject", "status", "attempts", "error", "send_at")
    return [{"id": str(d["_id"]), **{k: d.get(k) for k in keys}} for d in docs]
