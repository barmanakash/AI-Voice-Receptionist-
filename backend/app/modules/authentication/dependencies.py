"""FastAPI dependencies for authentication and authorization.

Purpose: resolve the authenticated user + organization for each request.
The organization comes from the signed token and is RE-VALIDATED against the
memberships collection on every request. The role is read from the database,
never from the token, so role changes and removals take effect immediately.
A client-supplied organization ID is never used.
"""
from dataclasses import dataclass

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import Settings, get_settings
from app.core.db import get_database
from app.core.permissions import has_permission
from app.core.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)

_UNAUTHENTICATED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


@dataclass
class AuthContext:
    user: dict
    organization_id: ObjectId
    role: str


async def get_current_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncIOMotorDatabase = Depends(get_database),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    if credentials is None:
        raise _UNAUTHENTICATED
    try:
        payload = decode_access_token(credentials.credentials, settings)
        user_id = ObjectId(payload["sub"])
        org_id = ObjectId(payload["org"])
    except (jwt.PyJWTError, InvalidId, KeyError):
        raise _UNAUTHENTICATED

    user = await db.users.find_one({"_id": user_id})
    if not user or not user.get("is_active", False):
        raise _UNAUTHENTICATED

    membership = await db.memberships.find_one(
        {"user_id": user_id, "organization_id": org_id}
    )
    if not membership:
        raise _UNAUTHENTICATED

    return AuthContext(user=user, organization_id=org_id, role=membership["role"])


def require_permission(permission: str):
    """Dependency factory: `Depends(require_permission("members:manage"))`."""

    async def checker(ctx: AuthContext = Depends(get_current_context)) -> AuthContext:
        if not has_permission(ctx.role, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return ctx

    return checker
