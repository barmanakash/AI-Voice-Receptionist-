"""CRM: leads and customers, with search, edit and CSV export."""
import csv
import io
import re
from datetime import date
from typing import Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Response
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.core.db import get_database
from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.modules.authentication.dependencies import AuthContext, require_permission

router = APIRouter(tags=["crm"])
allowed = require_permission("leads:manage")
FIELDS = {
    "leads": ("name", "phone", "email", "interest", "service_requested", "source", "status",
              "follow_up_date", "notes", "created_at"),
    "customers": ("name", "phone", "email", "notes", "tags", "call_count", "last_interaction"),
}


class LeadUpdate(BaseModel):
    status: Literal["new", "contacted", "interested", "converted", "lost"] | None = None
    follow_up_date: date | None = None
    notes: str | None = Field(None, max_length=2000)


class CustomerUpdate(BaseModel):
    notes: str | None = Field(None, max_length=2000)
    tags: list[str] | None = Field(None, max_length=20)


async def _rows(db, ctx, name: str, q: str = "", limit: int = 200) -> list[dict]:
    pattern = {"$regex": re.escape(q[:100]), "$options": "i"}
    filt = {"$or": [{"name": pattern}, {"phone": pattern}]} if q else None
    docs = await TenantCollection(db[name], ctx.organization_id).find_many(
        filt, limit=limit, sort=[("_id", -1)])
    return [{"id": str(d["_id"]), **{k: d.get(k) for k in FIELDS[name]}} for d in docs]


async def _update(db, ctx, name: str, item_id: str, body: BaseModel) -> None:
    col = TenantCollection(db[name], ctx.organization_id)
    try:
        oid = ObjectId(item_id)
    except InvalidId:
        raise HTTPException(404, "Not found")
    if not await col.find_one({"_id": oid}):
        raise HTTPException(404, "Not found")
    changes = body.model_dump(mode="json", exclude_unset=True)
    await col.update_one({"_id": oid}, {"$set": {**changes, "updated_at": utcnow()}})


@router.get("/leads")
async def list_leads(q: str = "", ctx: AuthContext = Depends(allowed),
                     db: AsyncIOMotorDatabase = Depends(get_database)):
    return await _rows(db, ctx, "leads", q)


@router.get("/customers")
async def list_customers(q: str = "", ctx: AuthContext = Depends(allowed),
                         db: AsyncIOMotorDatabase = Depends(get_database)):
    return await _rows(db, ctx, "customers", q)


@router.patch("/leads/{item_id}", status_code=204)
async def update_lead(item_id: str, body: LeadUpdate, ctx: AuthContext = Depends(allowed),
                      db: AsyncIOMotorDatabase = Depends(get_database)):
    await _update(db, ctx, "leads", item_id, body)


@router.patch("/customers/{item_id}", status_code=204)
async def update_customer(item_id: str, body: CustomerUpdate, ctx: AuthContext = Depends(allowed),
                          db: AsyncIOMotorDatabase = Depends(get_database)):
    await _update(db, ctx, "customers", item_id, body)


@router.get("/export/{name}.csv")
async def export(name: Literal["leads", "customers"], ctx: AuthContext = Depends(allowed),
                 db: AsyncIOMotorDatabase = Depends(get_database)):
    def safe(value):  # stop spreadsheet formula injection
        text = "" if value is None else str(value)
        risky = text.startswith(("=", "+", "-", "@", "\t", "\r"))
        return "'" + text if risky else text

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(FIELDS[name])
    for row in await _rows(db, ctx, name, limit=10_000):
        writer.writerow([safe(row[k]) for k in FIELDS[name]])
    return Response("\ufeff" + out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
