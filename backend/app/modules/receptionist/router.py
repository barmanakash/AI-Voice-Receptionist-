"""Receptionist endpoints: configure, preview greeting, activate/deactivate."""
from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.db import get_database
from app.modules.authentication.dependencies import (
    AuthContext,
    get_current_context,
    require_permission,
)
from app.modules.receptionist import service
from app.modules.receptionist.schemas import (
    PERSONALITY_PRESETS,
    GreetingOut,
    PresetOut,
    ReceptionistCreate,
    ReceptionistOut,
    ReceptionistUpdate,
)

router = APIRouter(prefix="/receptionist", tags=["receptionist"])


@router.get("/presets", response_model=list[PresetOut])
async def list_presets(_: AuthContext = Depends(get_current_context)):
    return [PresetOut(key=k, description=v) for k, v in PERSONALITY_PRESETS.items()]


@router.get("", response_model=ReceptionistOut)
async def get_receptionist(
    ctx: AuthContext = Depends(require_permission("receptionist:read")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_receptionist_out(await service.get_receptionist(db, ctx.organization_id))


@router.post("", response_model=ReceptionistOut, status_code=status.HTTP_201_CREATED)
async def create_receptionist(
    body: ReceptionistCreate,
    ctx: AuthContext = Depends(require_permission("receptionist:manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_receptionist_out(
        await service.create_receptionist(db, ctx.organization_id, body)
    )


@router.put("", response_model=ReceptionistOut)
async def update_receptionist(
    body: ReceptionistUpdate,
    ctx: AuthContext = Depends(require_permission("receptionist:manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_receptionist_out(
        await service.update_receptionist(db, ctx.organization_id, body)
    )


@router.get("/greeting", response_model=GreetingOut)
async def greeting_preview(
    ctx: AuthContext = Depends(require_permission("receptionist:read")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """The exact opening line callers will hear, including the AI disclosure."""
    text, language = await service.greeting_preview(db, ctx.organization_id)
    return GreetingOut(greeting=text, language=language)


@router.post("/activate", response_model=ReceptionistOut)
async def activate(
    ctx: AuthContext = Depends(require_permission("receptionist:manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_receptionist_out(
        await service.set_status(db, ctx.organization_id, "active")
    )


@router.post("/deactivate", response_model=ReceptionistOut)
async def deactivate(
    ctx: AuthContext = Depends(require_permission("receptionist:manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_receptionist_out(
        await service.set_status(db, ctx.organization_id, "inactive")
    )
