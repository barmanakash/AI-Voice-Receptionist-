"""Speech endpoints used by the browser simulator."""
import asyncio
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from app.modules.authentication.dependencies import require_permission
from app.modules.voice import providers

logger = logging.getLogger("voice_receptionist.voice")
router = APIRouter(prefix="/voice", tags=["voice"],
                   dependencies=[Depends(require_permission("receptionist:manage"))])
MAX_AUDIO_BYTES = 5 * 1024 * 1024
Lang = Literal["en", "hi"]


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: Lang = "en"


async def _run(work):
    try:
        return await asyncio.to_thread(work)
    except Exception:  # noqa: BLE001 - missing package, model or bad audio
        logger.exception("Speech processing failed")
        raise HTTPException(503, "Speech processing is unavailable")


@router.post("/transcribe")
async def transcribe(file: UploadFile, language: Lang = "en"):
    audio = await file.read(MAX_AUDIO_BYTES + 1)
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio is too large")
    return {"text": await _run(lambda: providers.get_stt().transcribe(audio, language))}


@router.post("/speak")
async def speak(body: SpeakIn):
    audio = await _run(lambda: providers.get_tts().synthesize(body.text, body.language))
    return Response(audio, media_type="audio/wav")
