"""Organization endpoints: current organization and team members.

All membership queries go through TenantCollection, so they are always scoped to the
authenticated organization.
"""
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, EmailStr, Field
from pymongo.errors import DuplicateKeyError

from app.core.db import get_database
from app.core.permissions import can_assign_role
from app.core.security import hash_password, utcnow
from app.core.tenant import TenantCollection
from app.modules.authentication.dependencies import AuthContext, require_permission
from app.modules.authentication.schemas import OrganizationOut

router = APIRouter(prefix="/organizations", tags=["organizations"])


class MemberOut(BaseModel):
    user_id: str
    email: EmailStr
    full_name: str
    role: str


class AddMemberRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=100)
    # Temporary password. Email invitations arrive with the notification service (Phase 12).
    password: str = Field(min_length=8, max_length=128)
    role: str


@router.get("/current", response_model=OrganizationOut)
async def current_organization(
    ctx: AuthContext = Depends(require_permission("org:read")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    org = await db.organizations.find_one({"_id": ctx.organization_id})
    return OrganizationOut(id=str(org["_id"]), name=org["name"])


@router.get("/members", response_model=list[MemberOut])
async def list_members(
    ctx: AuthContext = Depends(require_permission("members:read")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    memberships = await TenantCollection(db.memberships, ctx.organization_id).find_many(
        limit=500
    )
    user_ids = [m["user_id"] for m in memberships]
    users = {
        u["_id"]: u
        for u in await db.users.find({"_id": {"$in": user_ids}}).to_list(length=500)
    }
    return [
        MemberOut(
            user_id=str(m["user_id"]),
            email=users[m["user_id"]]["email"],
            full_name=users[m["user_id"]]["full_name"],
            role=m["role"],
        )
        for m in memberships
        if m["user_id"] in users
    ]


@router.post("/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
async def add_member(
    body: AddMemberRequest,
    ctx: AuthContext = Depends(require_permission("members:manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    if not can_assign_role(ctx.role, body.role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot assign this role")

    email = body.email.strip().lower()
    # An existing account is never attached to another organization without its consent.
    if await db.users.find_one({"email": email}):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")

    now = utcnow()
    try:
        user_id: ObjectId = (
            await db.users.insert_one(
                {
                    "email": email,
                    "password_hash": hash_password(body.password),
                    "full_name": body.full_name.strip(),
                    "is_active": True,
                    "email_verified": False,
                    "created_at": now,
                }
            )
        ).inserted_id
    except DuplicateKeyError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")

    try:
        await TenantCollection(db.memberships, ctx.organization_id).insert_one(
            {"user_id": user_id, "role": body.role, "created_at": now}
        )
    except Exception:
        await db.users.delete_one({"_id": user_id})
        raise

    return MemberOut(
        user_id=str(user_id), email=email, full_name=body.full_name.strip(), role=body.role
    )
