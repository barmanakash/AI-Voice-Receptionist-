"""Phone numbers and incoming-call setup (provider-independent logic).

Flow of a real call:
  1. The provider asks our callback URL where to stream the call. We map the dialled number to
     a business, check its receptionist is active, create the call record and a one-time token.
  2. We answer with a WebSocket URL containing that token. The provider connects to it.
  3. The WebSocket endpoint claims the token (single use, short life) and runs the call.

The token is what authenticates the audio stream: Exotel offers no request signature, so an
unguessable, single-use, two-minute token bound to one call replaces it.
"""
import asyncio
import logging
import secrets
from datetime import timedelta
from functools import lru_cache
from urllib.parse import urlsplit

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.core.config import Settings
from app.core.security import hash_token, utcnow
from app.core.tenant import TenantCollection
from app.core.validators import normalize_phone
from app.modules.agents import service as agent
from app.modules.billing import service as billing
from app.modules.businesses.service import mark_step_complete
from app.modules.telephony.base import IncomingCall, TelephonyProvider
from app.modules.telephony.exotel import SAMPLE_RATES
from app.modules.voice import providers

logger = logging.getLogger("voice_receptionist.telephony")

PROVIDER = "exotel"
TOKEN_TTL = timedelta(seconds=120)
MIN_SECRET_LENGTH = 24


def telephony_ready(settings: Settings) -> bool:
    """Real calls are off unless the provider, a strong callback secret and (in production)
    an https public address are all configured."""
    if settings.telephony_provider != PROVIDER:
        return False
    if len(settings.webhook_secret) < MIN_SECRET_LENGTH:
        return False
    if settings.app_env == "production" and not settings.backend_url.startswith("https://"):
        return False
    return True


def ws_base(backend_url: str) -> str:
    parts = urlsplit(backend_url)
    return f"{'wss' if parts.scheme == 'https' else 'ws'}://{parts.netloc}"


def exophones(settings: Settings) -> set[str]:
    """The numbers this platform owns at the provider (businesses may only connect these)."""
    return set(_parse_numbers(settings.exotel_numbers))


@lru_cache
def _parse_numbers(csv: str) -> frozenset[str]:
    numbers = set()
    for raw in csv.split(","):
        if raw.strip():
            try:
                numbers.add(normalize_phone(raw))
            except ValueError:
                logger.warning("Ignoring an invalid entry in EXOTEL_NUMBERS")
    return frozenset(numbers)


def number_view(doc: dict) -> dict:
    return {"id": str(doc["_id"]), "provider": doc["provider"], "number": doc["number"],
            "created_at": doc["created_at"]}


# ---------- a business's phone numbers (tenant-scoped) ----------
async def connect_number(db, org_id, settings: Settings, raw: str) -> dict:
    try:
        number = normalize_phone(raw)
    except ValueError:
        raise HTTPException(422, "Enter a valid phone number")
    if number not in exophones(settings):
        raise HTTPException(422, "This number is not available on this platform")
    col = TenantCollection(db.phone_numbers, org_id)
    try:
        await col.insert_one({"provider": PROVIDER, "number": number, "created_at": utcnow()})
    except DuplicateKeyError:
        raise HTTPException(409, "This number is already connected to a business")
    await mark_step_complete(db, org_id, "phone_number")
    return number_view(await col.find_one({"number": number}))


async def list_numbers(db, org_id) -> list[dict]:
    docs = await TenantCollection(db.phone_numbers, org_id).find_many(sort=[("created_at", 1)])
    return [number_view(d) for d in docs]


async def remove_number(db, org_id, number_id: str) -> None:
    try:
        oid = ObjectId(number_id)
    except InvalidId:
        raise HTTPException(404, "Number not found")
    if not await TenantCollection(db.phone_numbers, org_id).delete_one({"_id": oid}):
        raise HTTPException(404, "Number not found")


# ---------- incoming calls ----------
async def accept_call(db, settings: Settings, provider: TelephonyProvider,
                      incoming: IncomingCall) -> dict:
    """Returns {"url": <websocket url>} for the provider to connect the call to."""
    # The one deliberate cross-tenant lookup: which business owns the number that was dialled?
    # It is keyed by a number the platform owns, never by anything the caller controls.
    number = None
    if incoming.called:
        number = await db.phone_numbers.find_one({"provider": PROVIDER, "number": incoming.called})
    if not number:
        raise HTTPException(404, "This number is not connected to a business")
    org_id = number["organization_id"]

    receptionist = await TenantCollection(db.receptionists, org_id).find_one()
    if not receptionist or receptionist.get("status") != "active":
        raise HTTPException(409, "The receptionist is not active")
    await billing.require_minutes(db, org_id)  # 402: the provider moves to its next step

    # Replay protection: a provider call id can be used once.
    if await db.calls.find_one({"provider": PROVIDER, "provider_call_id": incoming.call_id}):
        raise HTTPException(409, "This call was already accepted")

    try:
        session = await agent.start_session(
            db, org_id, channel=PROVIDER, provider=PROVIDER, provider_call_id=incoming.call_id,
            customer_number=incoming.caller, business_number=incoming.called)
    except DuplicateKeyError:  # two identical requests raced
        raise HTTPException(409, "This call was already accepted")

    token = secrets.token_urlsafe(32)
    now = utcnow()
    await db.telephony_sessions.insert_one({
        "token_hash": hash_token(token), "organization_id": org_id,
        "session_id": ObjectId(session["session_id"]), "call_id": incoming.call_id,
        "greeting": session["reply"], "language": receptionist["language"],
        "used": False, "created_at": now, "expires_at": now + TOKEN_TTL})

    rate = settings.telephony_sample_rate
    rate = rate if rate in SAMPLE_RATES else 16000
    logger.info("Accepted %s call %s", PROVIDER, incoming.call_id)  # the token is never logged
    return {"url": provider.stream_url(ws_base(settings.backend_url), token, rate)}


async def claim_stream_token(db, token: str) -> dict | None:
    """Atomically uses up a stream token. Returns the call it belongs to, or None if the token
    is unknown, already used or expired."""
    return await db.telephony_sessions.find_one_and_update(
        {"token_hash": hash_token(token), "used": False, "expires_at": {"$gt": utcnow()}},
        {"$set": {"used": True, "connected_at": utcnow()}})


async def warm_up_speech() -> None:
    """Loads the speech models in the background at startup so the first call is not slow."""
    try:
        await asyncio.to_thread(providers.get_stt)
        await asyncio.to_thread(providers.get_tts)
        logger.info("Speech models loaded")
    except Exception:  # noqa: BLE001
        logger.exception("Speech models could not be loaded; real calls will be refused")
