"""Staff endpoints for availability and appointments."""
from datetime import date

from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, EmailStr, Field

from app.core.db import get_database
from app.core.tenant import TenantCollection
from app.core.validators import E164_PATTERN, TIME_PATTERN
from app.modules.appointments import service as booking
from app.modules.authentication.dependencies import AuthContext, require_permission
from app.modules.businesses.service import get_or_create_business

router = APIRouter(prefix="/appointments", tags=["appointments"])
allowed = require_permission("appointments:manage")


class When(BaseModel):
    date: date
    time: str = Field(pattern=TIME_PATTERN)


class Create(When):
    service_id: str
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(pattern=E164_PATTERN)
    email: EmailStr | None = None


@router.get("/availability")
async def availability(service_id: str, day: date, ctx: AuthContext = Depends(allowed),
                       db: AsyncIOMotorDatabase = Depends(get_database)):
    business = await get_or_create_business(db, ctx.organization_id)
    service = booking.find_service(business, service_id)
    slots = await booking.free_slots(db, ctx.organization_id, business, service, day)
    return [s["time"] for s in slots]


@router.get("")
async def upcoming(ctx: AuthContext = Depends(allowed),
                   db: AsyncIOMotorDatabase = Depends(get_database)):
    business = await get_or_create_business(db, ctx.organization_id)
    docs = await TenantCollection(db.appointments, ctx.organization_id).find_many(
        sort=[("start_at", -1)], limit=200)
    return [booking.view(d, business["timezone"]) for d in docs]


@router.post("", status_code=201)
async def create(body: Create, ctx: AuthContext = Depends(allowed),
                 db: AsyncIOMotorDatabase = Depends(get_database)):
    business = await get_or_create_business(db, ctx.organization_id)
    doc = await booking.book(
        db, ctx.organization_id, business, booking.find_service(business, body.service_id),
        body.date, body.time,
        {"name": body.name, "phone": body.phone, "email": body.email}, "staff")
    return booking.view(doc, business["timezone"])


@router.post("/{appointment_id}/reschedule")
async def reschedule(appointment_id: str, body: When, ctx: AuthContext = Depends(allowed),
                     db: AsyncIOMotorDatabase = Depends(get_database)):
    business = await get_or_create_business(db, ctx.organization_id)
    doc = await booking.reschedule(
        db, ctx.organization_id, business, appointment_id, body.date, body.time)
    return booking.view(doc, business["timezone"])


@router.post("/{appointment_id}/cancel", status_code=204)
async def cancel(appointment_id: str, ctx: AuthContext = Depends(allowed),
                 db: AsyncIOMotorDatabase = Depends(get_database)):
    await booking.cancel(db, ctx.organization_id, appointment_id)
