"""Authentication business logic.

Purpose: register, login, refresh-token rotation and logout.

Notes:
- Registration creates user + organization + owner membership. MongoDB standalone has
  no multi-document transactions, so partial writes are cleaned up on failure.
- Refresh tokens rotate on every use. Re-using an already-used token is treated as theft
  and revokes ALL refresh tokens of that user.
"""
import logging
from datetime import timedelta

from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.core.config import Settings
from app.core.permissions import BUSINESS_OWNER
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    ensure_aware,
    generate_refresh_token,
    hash_password,
    hash_token,
    utcnow,
    verify_password,
)
from app.modules.authentication.schemas import TokenResponse

logger = logging.getLogger("voice_receptionist.auth")

INVALID_CREDENTIALS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
)
INVALID_REFRESH = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token"
)


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def issue_tokens(
    db: AsyncIOMotorDatabase, settings: Settings, user_id: ObjectId, org_id: ObjectId
) -> TokenResponse:
    access = create_access_token(str(user_id), str(org_id), settings)
    refresh = generate_refresh_token()
    now = utcnow()
    await db.refresh_tokens.insert_one(
        {
            "token_hash": hash_token(refresh),
            "user_id": user_id,
            "organization_id": org_id,
            "created_at": now,
            "expires_at": now + timedelta(days=settings.jwt_refresh_ttl_days),
            "revoked": False,
        }
    )
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.jwt_access_ttl_minutes * 60,
    )


async def register(
    db: AsyncIOMotorDatabase,
    settings: Settings,
    *,
    email: str,
    password: str,
    full_name: str,
    business_name: str,
) -> TokenResponse:
    email = normalize_email(email)
    conflict = HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")
    if await db.users.find_one({"email": email}):
        raise conflict

    now = utcnow()
    user_id = org_id = None
    try:
        user_id = (
            await db.users.insert_one(
                {
                    "email": email,
                    "password_hash": hash_password(password),
                    "full_name": full_name.strip(),
                    "is_active": True,
                    "email_verified": False,
                    "created_at": now,
                }
            )
        ).inserted_id
        org_id = (
            await db.organizations.insert_one(
                {"name": business_name.strip(), "owner_id": user_id, "created_at": now}
            )
        ).inserted_id
        await db.memberships.insert_one(
            {
                "user_id": user_id,
                "organization_id": org_id,
                "role": BUSINESS_OWNER,
                "created_at": now,
            }
        )
    except DuplicateKeyError:
        await _cleanup_registration(db, user_id, org_id)
        raise conflict
    except Exception:
        await _cleanup_registration(db, user_id, org_id)
        logger.exception("Registration failed")
        raise

    logger.info("Registered user %s with organization %s", user_id, org_id)
    return await issue_tokens(db, settings, user_id, org_id)


async def _cleanup_registration(db, user_id, org_id) -> None:
    if org_id is not None:
        await db.organizations.delete_one({"_id": org_id})
    if user_id is not None:
        await db.users.delete_one({"_id": user_id})


async def login(
    db: AsyncIOMotorDatabase, settings: Settings, *, email: str, password: str
) -> TokenResponse:
    user = await db.users.find_one({"email": normalize_email(email)})
    # Always run a hash verification so timing does not reveal whether the email exists.
    password_ok = verify_password(password, user["password_hash"] if user else DUMMY_HASH)
    if not user or not password_ok or not user.get("is_active", False):
        raise INVALID_CREDENTIALS

    # A user currently signs in to their earliest membership.
    membership = await db.memberships.find_one(
        {"user_id": user["_id"]}, sort=[("created_at", 1)]
    )
    if not membership:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User does not belong to any organization")
    return await issue_tokens(db, settings, user["_id"], membership["organization_id"])


async def _revoke_all_for_user(db: AsyncIOMotorDatabase, user_id: ObjectId) -> None:
    await db.refresh_tokens.update_many(
        {"user_id": user_id}, {"$set": {"revoked": True, "revoked_at": utcnow()}}
    )


async def refresh(
    db: AsyncIOMotorDatabase, settings: Settings, *, refresh_token: str
) -> TokenResponse:
    doc = await db.refresh_tokens.find_one({"token_hash": hash_token(refresh_token)})
    if not doc:
        raise INVALID_REFRESH

    if doc.get("revoked"):
        logger.warning("Refresh token reuse detected for user %s", doc["user_id"])
        await _revoke_all_for_user(db, doc["user_id"])
        raise INVALID_REFRESH

    if ensure_aware(doc["expires_at"]) <= utcnow():
        raise INVALID_REFRESH

    # Claim the token atomically; a concurrent second use loses the race.
    claimed = await db.refresh_tokens.update_one(
        {"_id": doc["_id"], "revoked": False},
        {"$set": {"revoked": True, "revoked_at": utcnow()}},
    )
    if claimed.modified_count != 1:
        await _revoke_all_for_user(db, doc["user_id"])
        raise INVALID_REFRESH

    user = await db.users.find_one({"_id": doc["user_id"]})
    membership = await db.memberships.find_one(
        {"user_id": doc["user_id"], "organization_id": doc["organization_id"]}
    )
    if not user or not user.get("is_active") or not membership:
        raise INVALID_REFRESH

    return await issue_tokens(db, settings, user["_id"], membership["organization_id"])


async def logout(db: AsyncIOMotorDatabase, *, refresh_token: str) -> None:
    await db.refresh_tokens.update_one(
        {"token_hash": hash_token(refresh_token)},
        {"$set": {"revoked": True, "revoked_at": utcnow()}},
    )
