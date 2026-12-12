"""Database access.

Purpose: lazy MongoDB connection (the app can boot without MongoDB),
index creation, and a health check.
Redis and ChromaDB are not required yet (ChromaDB runs embedded in Phase 6).
"""
import logging

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import Settings, get_settings

logger = logging.getLogger("voice_receptionist.db")

_client: AsyncIOMotorClient | None = None


def get_database() -> AsyncIOMotorDatabase:
    """FastAPI dependency. Tests override this with an in-memory database."""
    global _client
    settings = get_settings()
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongodb_uri, tz_aware=True)
    return _client[settings.mongodb_db_name]


def close_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    await db.users.create_index("email", unique=True)
    await db.memberships.create_index(
        [("user_id", 1), ("organization_id", 1)], unique=True
    )
    await db.memberships.create_index("organization_id")
    await db.refresh_tokens.create_index("token_hash", unique=True)
    await db.refresh_tokens.create_index("user_id")
    # Mongo deletes expired refresh tokens automatically.
    await db.refresh_tokens.create_index("expires_at", expireAfterSeconds=0)
    # One business profile and one receptionist per organization (for now).
    await db.businesses.create_index("organization_id", unique=True)
    await db.receptionists.create_index("organization_id", unique=True)
    # Phase 5: leads captured by the agent, and temporary text-test conversations.
    await db.leads.create_index([("organization_id", 1), ("created_at", -1)])
    # Phase 9: the unique lock index is what prevents double booking.
    await db.appointments.create_index(
        [("organization_id", 1), ("locks", 1)], unique=True,
        partialFilterExpression={"locks": {"$exists": True}})
    await db.appointments.create_index([("organization_id", 1), ("start_at", 1)])
    await db.customers.create_index([("organization_id", 1), ("phone", 1)], unique=True)
    await db.agent_sessions.create_index([("organization_id", 1), ("updated_at", -1)])
    # Mongo deletes expired test conversations automatically (they contain personal details).
    await db.agent_sessions.create_index("expires_at", expireAfterSeconds=0)
    # Phase 10: call history and analytics read by organization, newest first.
    await db.calls.create_index([("organization_id", 1), ("started_at", -1)])
    await db.calls.create_index([("organization_id", 1), ("session_id", 1)])
    # Retention: Mongo deletes a call record (and its transcript) once expires_at passes.
    # expires_at is set from CALL_RETENTION_DAYS when the call starts.
    await db.calls.create_index("expires_at", expireAfterSeconds=0)
    # Phase 11: telephony. A number belongs to exactly one business (global, on purpose: it is
    # the routing table for incoming calls), and a provider call id can be accepted only once.
    await db.phone_numbers.create_index([("provider", 1), ("number", 1)], unique=True)
    await db.phone_numbers.create_index("organization_id")
    await db.calls.create_index(
        [("provider", 1), ("provider_call_id", 1)], unique=True,
        partialFilterExpression={"provider_call_id": {"$exists": True}})
    await db.telephony_sessions.create_index("token_hash", unique=True)
    await db.telephony_sessions.create_index("expires_at", expireAfterSeconds=0)
    # Phase 12: one message per event and channel; history expires.
    await db.notifications.create_index([("organization_id", 1), ("key", 1)], unique=True)
    await db.notifications.create_index([("status", 1), ("send_at", 1)])
    await db.notifications.create_index("expires_at", expireAfterSeconds=0)
    await db.notification_settings.create_index("organization_id", unique=True)
    # Phase 13: one subscription per organization.
    await db.subscriptions.create_index("organization_id", unique=True)


async def check_mongo(settings: Settings) -> str:
    client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=2000)
    try:
        await client.admin.command("ping")
        return "ok"
    except Exception as exc:  # noqa: BLE001 - report any failure as status
        logger.warning("MongoDB check failed: %s", exc)
        return "down"
    finally:
        client.close()
