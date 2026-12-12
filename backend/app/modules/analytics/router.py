"""Analytics endpoints for the business dashboard."""
from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.db import get_database
from app.modules.analytics import service
from app.modules.authentication.dependencies import AuthContext, require_permission

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
async def overview(days: int = Query(30, ge=1, le=90),
                   ctx: AuthContext = Depends(require_permission("analytics:read")),
                   db: AsyncIOMotorDatabase = Depends(get_database)):
    return await service.overview(db, ctx.organization_id, days)
