"""Authentication endpoints: /auth/register, /login, /refresh, /logout, /me."""
from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import Settings, get_settings
from app.core.db import get_database
from app.core.permissions import ROLE_PERMISSIONS
from app.modules.authentication import service
from app.modules.authentication.dependencies import AuthContext, get_current_context
from app.modules.authentication.schemas import (
    LoginRequest,
    MeResponse,
    OrganizationOut,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
    settings: Settings = Depends(get_settings),
):
    return await service.register(
        db,
        settings,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        business_name=body.business_name,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
    settings: Settings = Depends(get_settings),
):
    return await service.login(db, settings, email=body.email, password=body.password)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
    settings: Settings = Depends(get_settings),
):
    return await service.refresh(db, settings, refresh_token=body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: RefreshRequest, db: AsyncIOMotorDatabase = Depends(get_database)
):
    await service.logout(db, refresh_token=body.refresh_token)


@router.get("/me", response_model=MeResponse)
async def me(
    ctx: AuthContext = Depends(get_current_context),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    org = await db.organizations.find_one({"_id": ctx.organization_id})
    return MeResponse(
        user=UserOut(
            id=str(ctx.user["_id"]),
            email=ctx.user["email"],
            full_name=ctx.user["full_name"],
        ),
        organization=OrganizationOut(id=str(org["_id"]), name=org["name"]),
        role=ctx.role,
        permissions=sorted(ROLE_PERMISSIONS.get(ctx.role, set())),
    )
