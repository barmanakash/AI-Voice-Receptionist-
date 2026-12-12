"""Telephony endpoints: a business's phone numbers, and the Exotel callback + audio stream.

Real-call endpoints answer 404 unless TELEPHONY_PROVIDER=exotel and a strong WEBHOOK_SECRET are
configured, so a default install exposes nothing to the phone network.
"""
import asyncio
import contextlib
import hmac
import logging
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.db import get_database
from app.core.tenant import TenantCollection
from app.modules.agents import service as agent
from app.modules.agents.graph import get_llm
from app.modules.authentication.dependencies import AuthContext, require_permission
from app.modules.calls import service as calls
from app.modules.telephony import service
from app.modules.telephony.exotel import ExotelProvider
from app.modules.telephony.runner import CallConfig, CallRunner, Speech, serve
from app.modules.voice import providers

logger = logging.getLogger("voice_receptionist.telephony")
router = APIRouter(tags=["telephony"])
provider = ExotelProvider()


class NumberIn(BaseModel):
    number: str = Field(min_length=5, max_length=20)


async def load_speech() -> Speech:
    stt = await asyncio.to_thread(providers.get_stt)
    tts = await asyncio.to_thread(providers.get_tts)
    return Speech(transcribe=stt.transcribe, synthesize=tts.synthesize)


async def ensure_speech() -> None:
    """Refuse a call up front (so the provider moves on) if speech cannot be processed."""
    try:
        await load_speech()
    except Exception:  # noqa: BLE001
        logger.exception("Speech models unavailable")
        raise HTTPException(503, "Speech processing is unavailable")


# ---------- a business's phone numbers ----------
@router.get("/telephony/status")
async def telephony_status(ctx: AuthContext = Depends(require_permission("org:read")),
                           settings: Settings = Depends(get_settings)):
    ready = service.telephony_ready(settings)
    return {"provider": settings.telephony_provider, "real_calls_enabled": ready,
            "capabilities": asdict(provider.capabilities) if ready else None}


@router.get("/phone-numbers")
async def list_numbers(ctx: AuthContext = Depends(require_permission("org:read")),
                       db: AsyncIOMotorDatabase = Depends(get_database)):
    return await service.list_numbers(db, ctx.organization_id)


@router.post("/phone-numbers", status_code=201)
async def connect_number(body: NumberIn,
                         ctx: AuthContext = Depends(require_permission("org:update")),
                         db: AsyncIOMotorDatabase = Depends(get_database),
                         settings: Settings = Depends(get_settings)):
    return await service.connect_number(db, ctx.organization_id, settings, body.number)


@router.delete("/phone-numbers/{number_id}", status_code=204)
async def remove_number(number_id: str,
                        ctx: AuthContext = Depends(require_permission("org:update")),
                        db: AsyncIOMotorDatabase = Depends(get_database)):
    await service.remove_number(db, ctx.organization_id, number_id)


# ---------- Exotel ----------
@router.get("/telephony/exotel/{secret}/resolve")
async def exotel_resolve(secret: str, request: Request,
                         db: AsyncIOMotorDatabase = Depends(get_database),
                         settings: Settings = Depends(get_settings)):
    """The URL configured in Exotel's Voicebot applet. Exotel adds the call details as query
    parameters and expects {"url": "wss://..."} back. The secret in the path authenticates it."""
    if not service.telephony_ready(settings) or not hmac.compare_digest(
            secret.encode(), settings.webhook_secret.encode()):
        raise HTTPException(404, "Not found")
    try:
        incoming = provider.parse_incoming(dict(request.query_params))
    except ValueError as error:
        raise HTTPException(422, str(error))
    await ensure_speech()
    return await service.accept_call(db, settings, provider, incoming)


@router.websocket("/telephony/exotel/stream/{token}")
async def exotel_stream(websocket: WebSocket, token: str,
                        db: AsyncIOMotorDatabase = Depends(get_database),
                        settings: Settings = Depends(get_settings),
                        llm=Depends(get_llm)):
    if not service.telephony_ready(settings):
        await websocket.close(code=1008)
        return
    claim = await service.claim_stream_token(db, token)
    if claim is None:  # unknown, already used, or expired
        await websocket.close(code=1008)
        return
    try:
        speech = await load_speech()
    except Exception:  # noqa: BLE001
        logger.exception("Speech models unavailable")
        await websocket.close(code=1011)
        return

    await websocket.accept()
    org_id, session_id = claim["organization_id"], claim["session_id"]
    receptionist = await TenantCollection(db.receptionists, org_id).find_one() or {}

    def build(stream_id: str, sample_rate: int) -> CallRunner:
        config = CallConfig(
            sample_rate=sample_rate, language=claim["language"], greeting=claim["greeting"],
            fallback=receptionist.get("fallback_response", ""),
            max_seconds=receptionist.get("max_call_duration_seconds", 600),
            silence_prompt_seconds=settings.call_silence_prompt_seconds,
            vad_threshold=settings.call_vad_threshold)

        async def converse(text: str) -> dict:
            return await agent.send_message(db, org_id, str(session_id), text, llm)

        return CallRunner(send=websocket.send_text, provider=provider, stream_id=stream_id,
                          config=config, converse=converse, speech=speech)

    async def finish_record() -> None:
        await calls.finish(db, org_id, session_id)

    try:
        await serve(websocket, provider, build, finish_record)
    finally:
        with contextlib.suppress(Exception):
            await websocket.close()
